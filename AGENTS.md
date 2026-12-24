# AGENTS.md - Serv8 (extension) Operating Rules

> Binding for all AI agent work opened in the `serv8/` repo. Inherits the
> platform rules from the aggregation root `../AGENTS.md` (the canonical
> file); this file carries the shared digest below plus the serv8-specific
> facts and invariants. Nothing here loosens a platform rule.


## Identity and kind

- Domain unit: **extension** (`serv8/vertical-registry.json` declares
  `kind: extension` - the only one today). GitHub org: `serv-8`.
- Group version: `VERSION` = `1.0.0` (group `CHANGELOG.md` carried).
- Platform facade: `sentin8` git tag `sdk-v1.0.6`. Group facade: `serv8-sdk`,
  current tag `serv8-sdk-v1.3.0`.
- Registry: `vertical-registry.json` + `catalog.json` + `registry.md` (the
  readable registration contract).

## Repository map

| Repo | Role |
|---|---|
| `serv8-sdk/` | Facade SDK workspace (`serv8::…` namespace) |
| Service repos (`serv8:{service}` in `catalog.json`): `serv8-catalog/` `serv8-ticket/` `serv8-problem/` `serv8-change/` `serv8-cmdb/` `serv8-secops/` `serv8-ops/` `serv8-supplier/` `serv8-csi/` `serv8-agent/` `serv8-mcp/` | The ITSM chain (FitSM process-mapped) |
| `serv8-desk/` `serv8-portal/` `serv8-admin/` `serv8-board/` `serv8-approvals/` | Flutter apps (`apps` fragments) |
| `serv8-site/` + `serv8-sitestage/` | Public site (docs harvested) |
| `serv8-e2e/` | Playwright suite with the `guard` no-backdoor gate |
| `scripts/` | Group support scripts |

## Build, run, and enroll

- Group make targets: `help`, `init` (create the `serv8` database, apply
  every service's SQL), `enroll`, `build` (`build-sdk` ->
  `build-services`), `build-apps`, `test`, `test-apps`, `e2e`
  (`test-e2e` alias), `sqlx-prepare`, `clean`, `status`, `start`, `stop`,
  `restart-captain` (= captain upgrade-self; the one CLI-direct exception
  allowed as a make target).
- This group sources its own `.env` (per-service `SERV8_{SERVICE}_DATABASE_URL`
  DSNs) from the group root - the start/stop targets source it. Keep env
  additions in `.env` per-machine, never committed.
- `sqlx-prepare` regenerates `.sqlx` caches against the live dev DB before
  tests after SQL changes; group builds run `SQLX_OFFLINE=true`.
- Dependencies: `sentin8` git tag `sdk-v1.0.6`, `serv8` git tag
  `serv8-sdk-v1.3.0` - tags only; any dev-tree `[patch]` override is a
  defect to remove before merge.

## Registration contract

- `registry.md` is the authoritative declaration table: every service's
  registration fragment (`service-registration.json`), the binary's
  `--print-registration` sections (admin scopes, event triggers, schedules,
  SQL, M2M grants, PostgreSQL roles with `bypass_rls: false`, policy sets,
  relations, admin UI, service actions, OpenAPI), applied by
  `vertical init` + `vertical enroll`.
- Cross-schema reads: `registry.md` records the design intent - zero
  cross-schema grants for every service; inter-service reads ride events or
  owner APIs.

## Testing

- `serv8/serv8-e2e/` (Playwright + TypeScript): `make install` (npm ci +
  Chromium), `make lint` (tsc --noEmit), **`make guard` (the no-backdoor
  gate: fails if any spec reaches outside the UI/BFF proxy)**, `make test`
  (= lint + guard + full suite), `report`, `clean`.
- The guard is the enforceable form of the digest's UI-only rule - treat a
  guard failure as a test bug AND a spec bug, never weaken the probe.

## Group invariants

1. FitSM process coverage drives the service map (catalog SPM/SLM, ticket
   ISRM, problem PM, cmdb CONFM, change CHM/REL, secops ISM, ops SACM/CAPM/
   SRM, supplier SUPP/CRM, csi CSI, agent governance, mcp surface) - align
   process-to-service changes with `registry.md` + `DESIGN.md` updates.
2. The `guard` target is blocking in CI; no-backdoor means no direct SQL,
   no direct backend calls, no auth bypass in any spec.
3. The extension-vs-vertical distinction is declared, not inferred - keep
   `vertical-registry.json` `kind: extension` accurate as serv8 evolves.
4. MCP surface (`serv8-mcp`) is stateless - it must not grow its own
   database or persistence.

## Documentation map

- Group level: `README.md`, `DESIGN.md`, `BUSINESS.md`, `CHANGELOG.md`,
  `VERSION`, `registry.md`, `BACKLOG.md` (group-side notes; the platform
  root `backlog.md` remains the single backlog for stories).
- Per service/app: `README.md` + `DESIGN.md` + `BUSINESS.md` (+ `PRODUCT.md`,
  `SECURITY.md` where carried), refreshed in the same change per
  `documents.md`.

<!-- AGENTS-DIGEST-START -->
## Platform Rules Digest

The binding rule set, restated compactly. This block is the embeddable
source of truth: every domain-unit group (`{group}/AGENTS.md` in each
vertical and extension repo) carries it verbatim - verified by
`scripts/check-agents-md.sh`. The sections below the digest expand these
rules; when the digest and a long section disagree, the long section wins
and the digest is repaired.

- **English only** in all communication and all written artifacts.
- **No em/en-dash** (U+2014/U+2013) in any repo artifact - use a spaced
  plain hyphen. Range and compound hyphens keep plain `-`.
- **No machine-absolute paths** (`/home/...`, `/Users/...`, drive letters)
  in any artifact - repo-relative or runtime-resolved references only;
  dependency pins by git tag, never local path deps or `[patch]` shims.
- **Scratch files only under `/tmp/`** (system temp, never tracked); never
  pipe raw output into the transcript - redirect to a `/tmp/` file, then
  read a small window.
- **Terminal discipline**: no `!` inside double quotes; check every
  command's result before continuing; chain defensively.
- **Design-first**: no implementation without a design-doc update + a
  `backlog.md` story + the service `README.md`/`DESIGN.md`/`BUSINESS.md`
  refresh, in the same change as the code. Comments reference `DESIGN.md`.
- **Documentation follows `documents.md`**: greenfield, reality over plans,
  no migrations/history/dates in docs, rustdoc standard for public items.
- **No service counts and no implementation-language names** in doc/site
  prose ("eleven services", "Rust service", "Built with Rust" badges are
  banned); literal make targets, file names, and code-fence hints are fine.
- **Target state only** - no phases, waves, transitional defaults, or
  partial ships.
- **SDK version discipline**: platform SDK is `1.0.x`; only the patch
  component changes without owner approval; pins propagate by git tag.
- **Event names**: `vertical:service:resource:operation`, colon-separated,
  no dots. Scope names follow the same shape.
- **Zero vertical references in the platform group**; verticals never touch
  the platform database; every cross-service edge rides one of the four
  planes (`acme`/`auth`/`sys`/`bus`), one-way, never on the request path.
- **Restarts/deploys only via the group Makefile wrappers** (Sentin8:Captain
  under the hood); no `pkill`/`kill`/direct CLI when a make target exists.
- **Compile only via make targets** (`make build` at group root, the
  service repo's `make build`); never run `cargo build/check/clippy`
  directly; a warning-emitting build is not acceptable.
- **No migration code** - greenfield; change the `CREATE TABLE` schema and
  structs, re-run init; `sqlx::query!` caches are committed per repo.
- **E2E is UI-only** through the browser + BFF proxy; no direct SQL, no
  direct backend calls, no auth bypass in tests.
- **Tenant isolation is mandatory**: RLS + `FORCE ROW LEVEL SECURITY` on
  every tenant table, `set_tenant_context` awaited on the same connection,
  explicit `env_id` filters, Shield (`sentin8-policy`) decides authorization
  from live-resolved roles, `scope` only pre-filters.
- **Persistence via Sentin8:DB / Sentin8:Storage only**; secrets as
  references; capped connection pools; each service its own schema, its own
  PostgreSQL role - cross-schema reads declared `cross_schema_grants`,
  never blanket.
- **Service data access order**: membus refresh → Bus event → owner HTTP
  API; never another service's tables; events self-contained in payload;
  triggers declared in `vertical-registry.json`, registered at enroll.
- **Domains derive from `SENTIN8_DOMAIN`** - nothing hardcoded; Sentin8:Proxy
  is the single ingress; post-quantum TLS exclusive via `sentin8-tls`.
- **Flutter**: one shared package (`sentin8/sentin8-flutter`); apps never
  call backends directly - always `Bff8ApiClient` through Sentin8:BFF.
- **Group repos**: services/apps are sibling child repos, facade SDKs are
  separate tag-pinned git repos; registration via `catalog.json` +
  `service-registration.json` + the binary's `--print-registration`, applied
  by `sentin8-cli vertical init` / `vertical enroll`.
<!-- AGENTS-DIGEST-END -->
