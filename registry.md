# serv8 - Vertical Registry

Declarative registration contract for the serv8 vertical. Applied by
`sentin8-cli vertical init` then `sentin8-cli vertical enroll`. No vertical
knowledge is compiled into the platform; everything here is runtime data.

## Where declarations live

| Declaration | File | Applied by |
|---|---|---|
| Service identity and metadata (type, binary, subdomain, health path, exposure, start priority, telemetry property, `extra_env`) | `{service}/service-registration.json` | `vertical enroll` |
| Captain catalogue entry (binary, database env var) | `catalog.json` (vertical root) | Sentin8:Captain via `SENTIN8_CAPTAIN_CATALOG_PATHS` |
| Admin scopes, event triggers, schedules, SQL migrations, M2M grants, PostgreSQL roles + `cross_schema_grants`, policy sets, relations, admin UI, service actions, OpenAPI | The binary's `--print-registration --section=...` output (`Registration` in `{service}/src/registration.rs`) | `vertical enroll` |

The JSON fragment is identity and metadata only. Scopes, triggers, schedules,
SQL and grants are compile-time `const` slices emitted by the binary; the
`sql_dirs` JSON field is a legacy fallback that is inert once a binary resolves.

## Services

| Service | Binary | Schema | Process coverage |
|---|---|---|---|
| `serv8:catalog` | `serv8-catalog` | `catalog` | SPM, SLM |
| `serv8:ticket` | `serv8-ticket` | `ticket` | ISRM |
| `serv8:problem` | `serv8-problem` | `problem` | PM |
| `serv8:cmdb` | `serv8-cmdb` | `cmdb` | CONFM |
| `serv8:change` | `serv8-change` | `change` | CHM, REL |
| `serv8:secops` | `serv8-secops` | `secops` | ISM |
| `serv8:ops` | `serv8-ops` | `ops` | SACM, CAPM, SRM |
| `serv8:supplier` | `serv8-supplier` | `supplier` | SUPP, CRM |
| `serv8:csi` | `serv8-csi` | `csi` | CSI |
| `serv8:agent` | `serv8-agent` | `agent` | governance (BR-GOV-01..05) |
| `serv8:mcp` | `serv8-mcp` | - (stateless) | MCP surface (BR-GOV-04) |

## Admin scopes

Every service declares `{vertical}:{service}:{resource}:{action}` scopes in its
registration code. No broad `serv8:admin` or `serv8:read` scope exists.

## Event families

All event names follow `vertical:service:resource:operation` with colon
separators. See `DESIGN.md` §4 for the full emitted and consumed index.

## PostgreSQL roles

One role per service, `serv8_{service}_service`, declared with
`bypass_rls: false` and `database: "serv8"`. Cross-schema reads are declared
per table as SELECT-only `cross_schema_grants`; the design keeps them at zero for
every service in this vertical, which is why every inter-service read goes
through a public API or an event.

## Event triggers and schedules

Declared in code, emitted by `--print-registration --section=event_triggers` and
`--section=schedules`. The platform never hardcodes a serv8 trigger.

## Apps

Five Flutter web apps, each an independent repo registering itself through its
own `service-registration.json` `apps[]` block. Every app is thin: all backend
access rides the Sentin8:BFF `/proxy/{service}/...` path, and no token ever
reaches a client bundle. Each app requests only the scopes that cover its calls.

| App | Repo | Who it serves | Auth mode |
|---|---|---|---|
| `Serv8:Desk` | `serv8-desk` | Service desk, problem, config, change, security staff | staff |
| `Serv8:Portal` | `serv8-portal` | Requesters and customers - raise and track demand | customer |
| `Serv8:Admin` | `serv8-admin` | Environment admins, service owners, process owners | staff |
| `Serv8:Board` | `serv8-board` | Availability, capacity and operations owners | staff |
| `Serv8:Approvals` | `serv8-approvals` | Process owners and CAB members deciding parked gates | staff |

## End-to-end suite

`serv8-e2e` is the vertical's end-to-end repo (Playwright + TypeScript). It does
not register with the platform; it is a test harness that drives the five apps
and the BFF proxy only, provisioning its own org, environments, and app
instances through `sentin8-cli`. Its scenario catalogue is
`serv8-e2e/docs/SCENARIOS.md` (19 groups over all eleven services and all five
apps), and `serv8-e2e/scripts/guard-no-backdoor.ts` fails the build when any spec
reaches past the UI/BFF proxy.

The per-service SDUI admin pages (`GET /v1/admin/ui/{page}`, rendered by
Sentin8:Dash) remain: they are the field-level admin surface, and the apps are
the role-level surface. The two do not overlap - an app composes cross-record
work, an SDUI page edits one service's definition.

App scopes are the ones each app's client actually calls, declared in the app's
`service-registration.json`. `Serv8:Approvals` carries the narrowest set (the
two gate scopes); `Serv8:Admin` the widest (definition and governance writes).

## SQL

Applied by `vertical init` from the migrations the binary emits under
`--print-registration --section=sql` (tracked in `sys.vertical_migrations`). Each
service embeds its own DDL; there is no shared schema and no cross-schema write.
The seed rows (process codes, risk classes, CI classes, severity model) ship in the
own service's migration set.

## Governance invariants enforced at enrollment

1. Every one of the fourteen process codes must be present before any agent
   binding may be enabled.
2. Every process must carry an owner subject that resolves to a human identity
   in Sentin8:Auth.
3. No binding may be created above `shadow` at enrollment.

These are enrollment-time checks; the runtime checks are in `serv8-agent`
`DESIGN.md` §8.
