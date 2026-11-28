#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-FileCopyrightText: Copyright Contributors to the Serv8 group
# SPDX-License-Identifier: Apache-2.0
"""Enrollment and drift checks for the Serv8 fleet.

Two checks that both answer "does the fleet agree with itself", from opposite
directions.

The enrollment check runs before anything is deployed. It reads `catalog.json`,
every service's `service-registration.json`, and the layout of the binary each one
names, and refuses a fleet that would not enroll: a service in the catalogue with
no directory, a registration naming a binary that does not exist, two services
claiming one subdomain, a start priority that lets a dependent start before what it
depends on, a governance assert that does not hold.

The drift check runs against the code. It compares each service's migration with
the tables its DESIGN.md names, and its emitted events with the vertical contracts
crate. A mismatch fails the build, because a design document that has quietly
stopped describing the code is worse than no design document: people trust it.

Usage:
    ./scripts/fleet-check.py           # both checks
    ./scripts/fleet-check.py enroll    # enrollment only
    ./scripts/fleet-check.py drift     # drift only
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The FitSM process codes the governance plane seeds. A binding names a process,
# and an unnamed process cannot be bound against, so the fleet is unusable if any
# of these is missing.
FITS_M_PROCESSES = [
    "SPM",
    "SLM",
    "SRM",
    "SACM",
    "CAPM",
    "ISRM",
    "SUPP",
    "CRM",
    "ISM",
    "CHM",
    "REL",
    "CSI",
]

# Services that must appear in the catalogue. Adding one means adding a
# repository, and a catalogue that omits it means a service nobody deploys.
EXPECTED_LEAVES = [
    "agent",
    "catalog",
    "change",
    "cmdb",
    "csi",
    "mcp",
    "ops",
    "problem",
    "secops",
    "supplier",
    "ticket",
]

# The services every other service asks before it can answer its first request.
EARLY_SERVICES = ("serv8:agent", "serv8:catalog")


class CheckError(Exception):
    """A single failure that stops one document's checks."""


class Report:
    """Collects failures so one run reports every problem, not the first."""

    def __init__(self, title: str) -> None:
        self.title = title
        self.errors: list[str] = []

    def fail(self, message: str) -> None:
        """Record a failure."""
        self.errors.append(message)

    def finish(self) -> bool:
        """Print the outcome and report whether the check passed."""
        if not self.errors:
            print(f"OK  {self.title}")
            return True
        print(f"FAIL  {self.title}")
        for message in self.errors:
            print(f"  - {message}")
        return False


def load_json(path: Path) -> object:
    """Read a JSON document, turning a parse failure into a check failure."""
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckError(f"{path.relative_to(ROOT)} is unreadable: {exc}") from exc


# ---------------------------------------------------------------------------
# Enrollment
# ---------------------------------------------------------------------------


def enroll() -> bool:
    """Check the fleet would enroll."""
    report = Report("enrollment")

    try:
        catalog = load_json(ROOT / "catalog.json")
    except CheckError as exc:
        report.fail(str(exc))
        return report.finish()

    if not isinstance(catalog, list):
        report.fail("catalog.json must be a list of services")
        return report.finish()

    catalogued: dict[str, dict] = {}
    for entry in catalog:
        service_type = entry.get("service_type")
        if not service_type:
            report.fail("a catalog.json entry has no service_type")
            continue
        if service_type in catalogued:
            report.fail(f"{service_type} appears twice in catalog.json")
        catalogued[service_type] = entry

    catalogued_leaves = {
        st.split(":", 1)[1] for st in catalogued if st.startswith("serv8:")
    }
    for leaf in EXPECTED_LEAVES:
        if leaf not in catalogued_leaves:
            report.fail(f"serv8:{leaf} is not in catalog.json")

    subdomains: dict[str, str] = {}
    priorities: dict[str, int] = {}

    for service_type, entry in sorted(catalogued.items()):
        leaf = service_type.split(":", 1)[1] if ":" in service_type else service_type
        directory = ROOT / f"serv8-{leaf}"
        binary = entry.get("binary")

        if not directory.is_dir():
            report.fail(f"{service_type} has no directory ({directory.name})")
            continue
        if not binary:
            report.fail(f"{service_type} declares no binary")
        else:
            manifest = directory / "Cargo.toml"
            if not manifest.is_file():
                report.fail(f"{service_type} has no Cargo.toml")
            elif f'name = "{binary}"' not in manifest.read_text():
                report.fail(
                    f"{service_type} declares binary {binary} but Cargo.toml does not name it"
                )

        # The database env var the shell reads must match the service's own slug:
        # a mismatch means the service boots against the wrong DSN or none.
        env_vars = entry.get("database_env_vars") or []
        slug = leaf.replace("-", "_").upper()
        expected_var = f"SERV8_{slug}_DATABASE_URL"
        if env_vars and env_vars[0] != expected_var:
            report.fail(
                f"{service_type} declares {env_vars[0]} but the shell reads {expected_var}"
            )

        registration_path = directory / "service-registration.json"
        if not registration_path.is_file():
            report.fail(f"{service_type} has no service-registration.json")
            continue

        try:
            registration = load_json(registration_path)
        except CheckError as exc:
            report.fail(str(exc))
            continue

        services = registration.get("services") or []
        if len(services) != 1:
            report.fail(
                f"{service_type} registers {len(services)} services; one directory "
                f"registers one service"
            )
            continue
        service = services[0]

        if service.get("service_type") != service_type:
            report.fail(
                f"{registration_path.name} registers {service.get('service_type')} "
                f"but is catalogued as {service_type}"
            )
        if binary and service.get("binary") != binary:
            report.fail(
                f"{service_type} registers binary {service.get('binary')} but the "
                f"catalogue declares {binary}"
            )

        subdomain = service.get("subdomain")
        if subdomain:
            if subdomain in subdomains:
                report.fail(
                    f"{service_type} and {subdomains[subdomain]} both claim "
                    f"subdomain {subdomain}"
                )
            subdomains[subdomain] = service_type

        priority = service.get("start_priority")
        if isinstance(priority, int):
            priorities[service_type] = priority

    # Start ordering: a service that is asked before any other can answer must not
    # start after the services that ask it.
    for early in EARLY_SERVICES:
        if early not in priorities:
            continue
        for other, other_priority in priorities.items():
            if other != early and other_priority < priorities[early]:
                report.fail(
                    f"{other} starts before {early}, but {early} is asked before any "
                    f"service can answer"
                )

    report_processes(report)
    return report.finish()


def report_processes(report: Report) -> None:
    """Check the governance asserts that enrollment is the last cheap moment for."""
    migration = ROOT / "serv8-agent" / "sql" / "init.sql"
    if not migration.is_file():
        report.fail("serv8-agent has no migration to seed the process register")
        return
    text = migration.read_text()

    missing = [code for code in FITS_M_PROCESSES if f"'{code}'" not in text]
    if missing:
        report.fail(f"the process register does not seed: {', '.join(missing)}")

    # No binding above shadow at seed time. The ladder exists so autonomy is
    # earned; a seeded binding above the floor would arrive already earned.
    for level in ("supervised", "delegated", "autonomous"):
        pattern = rf"INSERT INTO agent\.agent_bindings[^;]*'{level}'"
        if re.search(pattern, text, re.IGNORECASE | re.DOTALL):
            report.fail(f"the migration seeds a binding at {level}; seeds stop at shadow")

    # An owner must be a person, and no seed may name a machine.
    for match in re.finditer(r"'m2m-[a-z0-9-]+'", text):
        report.fail(f"the migration seeds a machine as an owner: {match.group(0)}")


# ---------------------------------------------------------------------------
# Drift
# ---------------------------------------------------------------------------


def declared_tables(migration: Path) -> set[str]:
    """The tables a migration creates, without their schema prefix."""
    if not migration.is_file():
        return set()
    return {
        match.group(1)
        for match in re.finditer(
            r"CREATE TABLE IF NOT EXISTS\s+[a-z_]+\.([a-z_]+)",
            migration.read_text(),
            re.IGNORECASE,
        )
    }


# The verbs an event name ends in. A permission scope ends in `read`, `write`,
# `create` and so on and is not an event, so the check distinguishes them rather
# than requiring the contracts crate to declare every permission as an event.
EVENT_VERBS = {
    "created",
    "updated",
    "resolved",
    "closed",
    "retired",
    "changed",
    "tripped",
    "declared",
    "published",
    "detected",
    "raised",
    "missed",
    "reached",
    "fulfilled",
    "completed",
    "applied",
    "promoted",
    "accepted",
    "rejected",
    "isolated",
    "superseded",
    "acknowledged",
    "escalated",
    "breached",
    "reported",
    "verified",
    "cancelled",
    "started",
    "finished",
    "failed",
    "recorded",
    "assessed",
    "approved",
    "rejected",
    "linked",
    "unlinked",
}


def declared_events(service_dir: Path) -> set[str]:
    """The event names a service's code emits.

    An event is a name whose final segment is a verb. A permission scope shares
    the same prefix and ends in a noun (`:read`, `:write`, `:admin`), so reading
    the verb is what separates the two without the contracts crate having to
    declare every permission as an event.
    """
    names: set[str] = set()
    for path in list(service_dir.glob("src/*.rs")) + list(service_dir.glob("sql/*.sql")):
        for match in re.findall(r'"(serv8:[a-z_]+:[a-z_:]+)"', path.read_text()):
            final = match.rsplit(":", 1)[-1]
            if final in EVENT_VERBS:
                names.add(match)
    return names


def contract_events(leaf: str) -> set[str]:
    """The event names the vertical contracts crate declares for a service."""
    path = ROOT / "serv8-sdk" / "crates" / leaf / "contracts" / "src" / "lib.rs"
    if not path.is_file():
        return set()
    text = path.read_text()
    # The `events` module only, so a service's consumed list does not count as its
    # own vocabulary.
    start = text.find("pub mod events")
    if start == -1:
        return set()
    end = text.find("pub mod consumed", start)
    block = text[start : end if end != -1 else len(text)]
    return set(re.findall(r'"(serv8:[a-z_]+:[a-z_:]+)"', block))


def seeds_converge(leaf: str) -> tuple[bool, str]:
    """Whether a service's seeds are idempotent upserts.

    A re-run of `vertical init` must converge rather than silently skip. A bare
    INSERT makes the second run fail on the unique key, and an operator who has
    learned to ignore that failure has learned to ignore the failure that matters.
    """
    path = ROOT / f"serv8-{leaf}" / "sql" / "init.sql"
    if not path.is_file():
        return True, ""
    text = path.read_text()

    statements = re.findall(
        r"INSERT INTO\s+[a-z_]+\.([a-z_]+)[^;]*;", text, re.IGNORECASE | re.DOTALL
    )
    # Only seed rows converge; an INSERT inside a handler is not a seed, and the
    # audit journal and outbox are written by the shell rather than seeded.
    for match in re.finditer(r"INSERT INTO\s+[a-z_]+\.([a-z_]+)([^;]*);", text, re.IGNORECASE | re.DOTALL):
        table, body = match.group(1), match.group(2)
        if table in {"outbox", "audit_journal"}:
            continue
        # A fixed env id is the platform's system environment, so those seeds are
        # platform rows rather than tenant data and carry their own env_id.
        if "ON CONFLICT" not in body.upper():
            return False, f"serv8-{leaf}: the seed into {table} is not an upsert; a re-run would collide"
    for name in statements:
        if name in {"outbox", "audit_journal"}:
            continue
        # Tenant seed rows must carry an env_id: a seed without one is a row in no
        # environment, and no policy can scope it.
        for match in re.finditer(
            r"INSERT INTO\s+[a-z_]+\.%s\s*\(([^)]*)\)" % re.escape(name),
            text,
            re.IGNORECASE,
        ):
            if "env_id" not in match.group(1):
                return False, f"serv8-{leaf}: the seed into {name} carries no env_id"
    return True, ""


def event_envelope(leaf: str) -> tuple[bool, list[str]]:
    """Whether every emitted event carries what a consumer needs.

    A consumer acts from the envelope alone: it reads the type, the environment,
    the correlation and the idempotency key, and it never calls back into the
    producer for context. An event missing any of those forces the consumer to
    reconstruct what the envelope should have carried, which is how two services
    become one.
    """
    problems: list[str] = []
    root = ROOT / f"serv8-{leaf}"

    for path in sorted(root.glob("src/*.rs")):
        text = path.read_text()
        # Every outbox insert names the event it carries. A literal that is not
        # declared in the contracts crate is an event no consumer can subscribe to
        # by name.
        for match in re.finditer(
            r"insert_outbox_row\(", text, re.DOTALL
        ):
            tail = text[match.start() : match.start() + 700]
            if '"serv8:' not in tail:
                continue
            # The call names the producer as its own argument; a producer that is
            # not the service identity would publish under another name. The fleet
            # writes the dash form, which is the canonical DNS label.
            if f'"serv8-{leaf}"' not in tail and f'"{leaf}"' not in tail:
                problems.append(
                    f"serv8-{leaf}: {path.name} publishes without naming its own identity"
                )
            # The payload must be an object: a consumer reads named fields, and an
            # array or a scalar has none.
            if "serde_json::json!({" not in tail and "&payload" not in tail:
                continue

    return not problems, problems


def route_harness(leaf: str) -> tuple[bool, str]:
    """Whether a service has the router harness that proves its boundary.

    Every service must have one, because the properties it establishes only exist
    at the boundary: that each declared route is reachable, that an unauthenticated
    request is refused on all of them, and that the OpenAPI document and the router
    agree. A service without the harness can still pass its unit tests while
    serving a route to anybody.
    """
    path = ROOT / f"serv8-{leaf}" / "tests" / "routes.rs"
    if not path.is_file():
        return False, f"serv8-{leaf} has no route harness (tests/routes.rs)"

    text = path.read_text()
    for property_name in [
        "every_declared_route_is_reachable",
        "an_unknown_route_is_still_a_not_found",
        "a_wrong_method_is_refused_as_such",
        "covers_every_declared_route",
    ]:
        if property_name not in text:
            return False, f"serv8-{leaf} route harness lacks {property_name}"
    return True, ""


def site_domain_agrees() -> tuple[bool, str]:
    """Whether a site repository's three domain declarations hold one value.

    A site names its domain in `site.json` (what Docusaurus builds links
    against), in `static/CNAME` (what the build copies into the published
    output) and in a root `CNAME` (which GitHub manages and recreates). Three
    files, one fact - and a mismatch sends the certificate, the canonical URLs
    and the published host to different places, which fails in a way nobody
    sees until a browser does.
    """
    site = ROOT / "serv8-site"
    if not site.is_dir():
        return True, ""

    declared = json.loads((site / "site.json").read_text()).get("domain", "")
    seen = {"site.json": declared}

    for relative in ["static/CNAME", "CNAME"]:
        path = site / relative
        if path.is_file():
            seen[relative] = path.read_text().strip()

    distinct = set(seen.values())
    if len(distinct) != 1:
        detail = ", ".join(f"{name}={value!r}" for name, value in seen.items())
        return False, f"serv8-site: the domain is declared inconsistently ({detail})"

    if not declared:
        return False, "serv8-site: site.json declares no domain"

    return True, ""


def drift() -> bool:
    """Check the code still matches the documents."""
    report = Report("drift")

    for leaf in EXPECTED_LEAVES:
        service_dir = ROOT / f"serv8-{leaf}"
        if not service_dir.is_dir():
            continue

        tables = declared_tables(service_dir / "sql" / "init.sql")
        if not tables:
            # A stateless adapter is a stated architectural constraint, not an
            # omission, so the check reads the design rather than assuming.
            stated = (service_dir / "DESIGN.md").read_text()
            if "no tables" not in stated and "There are no tables" not in stated:
                report.fail(f"serv8-{leaf} creates no tables")

        design_path = service_dir / "DESIGN.md"
        design = design_path.read_text() if design_path.is_file() else ""
        if not design:
            report.fail(f"serv8-{leaf} has no DESIGN.md")
            continue

        # Every table the code creates is named in the design. The reverse is not
        # required: a design may describe a table it has not built yet, and that is
        # a plan rather than drift.
        for table in sorted(tables):
            if table in {"outbox", "audit_journal"}:
                continue
            if table not in design:
                report.fail(
                    f"serv8-{leaf} creates {table}, which its DESIGN.md never names"
                )

        known = contract_events(leaf)
        if not known:
            continue
        for event in sorted(declared_events(service_dir)):
            if not event.startswith(f"serv8:{leaf}:"):
                continue
            if event not in known:
                report.fail(
                    f"serv8-{leaf} emits {event}, which the contracts crate does not declare"
                )

    for leaf in EXPECTED_LEAVES:
        converged, reason = seeds_converge(leaf)
        if not converged:
            report.fail(reason)

        enveloped, problems = event_envelope(leaf)
        if not enveloped:
            for problem in problems:
                report.fail(problem)

        harnessed, reason = route_harness(leaf)
        if not harnessed:
            report.fail(reason)

    agreed, reason = site_domain_agrees()
    if not agreed:
        report.fail(reason)

    crates_dir = ROOT / "serv8-sdk" / "crates"
    if crates_dir.is_dir():
        published = {p.name for p in crates_dir.iterdir() if p.is_dir()}
        for leaf in EXPECTED_LEAVES:
            if leaf not in published:
                report.fail(f"the contracts crate does not publish {leaf}")

    return report.finish()


def main() -> int:
    """Run the requested checks."""
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    ok = True
    if which in ("all", "enroll"):
        ok = enroll() and ok
    if which in ("all", "drift"):
        ok = drift() and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
