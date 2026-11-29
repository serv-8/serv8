# serv8 - Detailed Design Document (Extension)

> Audience: maintainers, reviewers, and architects modifying the extension.
> serv8 is an **Extension**, not a Vertical (`sentin8/DESIGN.md` §1.1): its
> user is the organisation that operates Sentin8, not an external market.
> This document covers what is only visible at the extension level: the
> `serv8` database, the cross-service flows, the runtime registration
> contract, the failure and recovery posture, and the extension-wide
> invariants. Per-service wire-level and table-level detail lives beside each
> service in `{service}/DESIGN.md`. Business functionality and the BR-*
> traceability live in `BUSINESS.md`.

## 1. Scope & Context

The vertical owns the `serv8` PostgreSQL **database** (created by
`sentin8-cli vertical init`), eleven services, the SDK facade, the five operator
apps, and the runtime registrations installed by `vertical enroll` (services,
admin scopes, event triggers, admin UI, service actions, apps). It owns no
platform infrastructure and holds no platform-database connection.

**What serv8 owns:** the IT service management domain - the service catalogue,
contracts (SLA/OLA/UC), tickets, problems and known errors, configuration items
and their dependency graph, changes and releases, security incidents, service
availability and capacity records, suppliers and customers, the improvement
register, and the process-owner / agent-binding governance records.

**The five apps** (`registry.md` § Apps) are the role-level operator surface.
Each is a Flutter web repo that reads services only through the Sentin8:BFF
`/proxy/{service}/...` path and holds no token:

| App | Role-level surface | Services it calls |
|---|---|---|
| `serv8-desk` | staff workbench - queue, triage, problems, estate, changes, cases | ticket, problem, cmdb, change, secops, catalog, agent |
| `serv8-portal` | requester self-service - raise, track, self-help | ticket, catalog, problem |
| `serv8-admin` | definition and governance console | catalog, agent |
| `serv8-board` | operations board - breach, availability, capacity, DR | ops |
| `serv8-approvals` | the human decision queue for parked gates | agent |

The field-level admin surface remains the per-service SDUI pages served by
`GET /v1/admin/ui/{page}` and rendered by Sentin8:Dash. The two surfaces do not
overlap and neither is a second source of truth: both write through the service
that owns the record.

**What serv8 explicitly does not own:**

| Concern | Owner |
|---|---|
| Identity, token issuance, JWKS, M2M credentials | Sentin8:Auth |
| Org and environment lifecycle, audit ingest, hostname resolution | Sentin8:Sys |
| Durable event delivery, streams, DLQ | Sentin8:Bus |
| Multi-step approval workflow execution | Sentin8:Flow |
| Scheduling of recurring agent runs | Sentin8:Cron |
| Model inference, tool dispatch, run records, approval state | Sentin8:AI |
| Client-facing proxy, token custody | Sentin8:BFF |
| Admin UI rendering | Sentin8:Dash (SDUI) |
| Object storage for attachments, runbook artifacts | Sentin8:Storage |

### System context

```mermaid
graph TD
    subgraph users["Actors"]
        HUM["Human: process owner,<br/>agent, approver, requester"]
        AGT["AI agent<br/>(cert-bound M2M identity)"]
        EXT["External system<br/>monitoring · SIEM ·<br/>vendor · CI/CD · IdP"]
    end

    subgraph plat["Sentin8 platform"]
        BFF["Sentin8:BFF"]
        AUTH["Sentin8:Auth"]
        AI["Sentin8:AI"]
        BUS["Sentin8:Bus"]
        FLOW["Sentin8:Flow"]
        CRON["Sentin8:Cron"]
        SYS["Sentin8:Sys"]
        DASH["Sentin8:Dash"]
        STOR["Sentin8:Storage"]
    end

    subgraph s8["serv8 vertical"]
        SVC["11 services<br/>(catalog · ticket · problem · cmdb ·<br/>change · secops · ops · supplier · csi ·<br/>agent · mcp)"]
        DB[("serv8 database")]
    end

    HUM -->|"HTTPS + user token"| BFF
    BFF -->|"delegated token"| SVC
    AGT -->|"M2M token + tool dispatch"| AI
    AI -->|"M2M token, public API"| SVC
    EXT -->|"M2M token or webhook secret"| SVC
    SVC <--> DB
    SVC -->|"outbox row, then produce"| BUS
    BUS -->|"stream consume + ACK"| SVC
    SVC -->|"workflow create/resume"| FLOW
    FLOW -->|"proxy-back to /v1/internal"| SVC
    CRON -->|"scheduled entry"| AI
    SVC -->|"POST /v1/audit"| SYS
    SVC -->|"object put/get"| STOR
    DASH -->|"SDUI page fetch"| SVC
    SVC -.->|"JWKS verify + DCR register"| AUTH
```

### Container view

```mermaid
graph TD
    subgraph api["API layer (per service)"]
        R1["/v1 public routes<br/>user + M2M"]
        R2["/v1/internal routes<br/>proxy-back only"]
        R3["/v1/admin routes<br/>RFU + admin scopes"]
        R4["GET /v1/admin/ui/{page}<br/>SDUI definitions"]
    end
    subgraph dom["Domain layer (per service)"]
        D1["pure domain functions<br/>state transitions + invariants"]
        D2["agent-facing operations<br/>declared as service_actions"]
    end
    subgraph store["Storage layer"]
        S1["sqlx pool (capped at 3)<br/>per-service role"]
        S2["{service}.outbox"]
        S3["{service}.audit_journal"]
        S4[("serv8 database<br/>own schema only")]
    end
    subgraph async["Workers (per service)"]
        W1["outbox relay<br/>post-commit push to Bus"]
        W2["event consumer<br/>SSE + ACK"]
        W3["audit pusher<br/>journal -> Sys"]
        W4["cron-driven jobs<br/>(SLA scan, discovery, reports)"]
    end
    R1 & R2 & R3 & R4 --> D1
    D1 --> D2
    D1 --> S1
    S1 --> S4
    D1 --> S2
    D1 --> S3
    W1 --> S2
    W1 -->|"POST /v1/produce"| BUSOUT["Sentin8:Bus"]
    W2 -->|"SSE consume"| BUSOUT
    W3 --> S3
    W3 -->|"POST /v1/audit"| SYSOUT["Sentin8:Sys"]
```

## 2. Runtime Architecture

Each of the eleven services is a standard Sentin8 service: axum router, the
shared authorization pipeline, a capped sqlx pool on its own schema, an outbox
relay, an event consumer group, and an audit pusher. What varies between
services is the domain and the agent-facing operations.

### The owner / executor flow (BR-GOV-01, BR-GOV-03, BR-GOV-05)

The vertical's central sequence. It runs whenever an agent tries to act on a
record. The authority is `Serv8:Agent`; the execution is `Sentin8:AI`; the
approval is `Sentin8:Flow`; the approval decision belongs to the human owner.

```mermaid
sequenceDiagram
    autonumber
    participant CRON as Sentin8:Cron
    participant AI as Sentin8:AI
    participant AGT as Serv8:Agent
    participant DOM as domain service<br/>(ticket · cmdb · change)
    participant FLOW as Sentin8:Flow
    participant OWN as Human process owner
    participant SYS as Sentin8:Sys

    CRON->>AI: scheduled run (agent name + trigger)
    AI->>AGT: M2M GET /v1/bindings/{agent}
    AGT->>AGT: resolve process -> owner -> autonomy level
    AGT-->>AI: {process, owner_sub, autonomy, allowed_risk_classes}
    AI->>AI: run turn: prompt + tools + policy
    AI->>DOM: tool dispatch (M2M, agent scopes)
    alt autonomy = shadow
        DOM-->>AI: 403 write denied (shadow holds read scopes only)
        AI->>AI: record recommendation in ai.runs.context_plan
    else autonomy = execute_gated and risk class gated
        DOM-->>AI: 202 awaiting_approval (approval id)
        AI->>FLOW: create approval workflow (correlation = run id)
        FLOW->>OWN: approval task (SDUI page + notification)
        OWN->>FLOW: approve / deny
        FLOW->>DOM: POST /v1/internal/approvals/{id}/apply (M2M)
        DOM->>DOM: re-validate scope + autonomy, then apply
        DOM-->>AI: applied (or denied)
    else autonomy = execute_auto
        DOM->>DOM: apply + write audit_journal
        DOM-->>AI: applied
    end
    DOM->>SYS: POST /v1/audit (decision + actor + before/after)
    AI->>SYS: POST /v1/audit (run, prompt hash, tool calls, confidence)
```

The gate is enforced in the **domain service**, not only in the agent plane.
An agent that calls `POST /v1/incidents/{id}/resolve` directly with an
`execute_auto` binding still passes the domain service's own check: the
service reads the binding, compares the declared autonomy and risk class of the
operation, and rejects or parks the write. The agent plane is the orchestrator;
the domain is the enforcement point.

### Cross-process event flow

```mermaid
sequenceDiagram
    autonumber
    participant TKT as Serv8:Ticket
    participant BUS as Sentin8:Bus
    participant PRB as Serv8:Problem
    participant CHG as Serv8:Change
    participant OPS as Serv8:Ops
    participant CSI as Serv8:CSI

    TKT->>TKT: INSERT ticket.outbox (same tx as incident close)
    TKT->>BUS: relay: POST /v1/produce (M2M, idempotency = row id)
    BUS-->>PRB: SSE consume serv8:ticket:incident:closed
    PRB->>PRB: embed + cluster; if recurrence -> problem candidate
    PRB->>PRB: INSERT problem.outbox (serv8:problem:problem:created)
    PRB->>BUS: relay: produce
    BUS-->>TKT: SSE consume problem:created (KEDB updated)
    BUS-->>OPS: SSE consume incident families (SLA + volume metrics)
    OPS->>OPS: rolling SLA breach probability per open ticket
    OPS->>OPS: INSERT ops.outbox (serv8:ops:sla:breach_risk:raised)
    OPS->>BUS: relay: produce
    BUS-->>TKT: SSE consume breach_risk (priority boost, gated write)
    BUS-->>CHG: SSE consume cmdb:ci:changed (blast radius invalidation)
    BUS-->>CSI: SSE consume ticket:closed + change:completed
    CSI->>CSI: weekly optimisation scan input
```

### Agent roster and trigger bindings

```mermaid
graph LR
    subgraph intake["Intake (event-triggered)"]
        T1["Triage Agent<br/>multi-channel intake"]
        T3["Major Incident Agent<br/>spike detection"]
    end
    subgraph analyse["Analysis (event + scheduled)"]
        A1["SLA Monitor<br/>scheduled 1m"]
        A2["Problem Detection<br/>on incident close"]
        A3["Change Risk<br/>on change submit"]
        A4["Discovery<br/>scheduled + drift"]
    end
    subgraph execute["Execution (gated)"]
        E1["Resolver Agent<br/>IdP + cloud actions"]
        E2["Release Agent<br/>post-deploy verify"]
        E3["Security Triage Agent<br/>containment"]
    end
    subgraph improve["Improvement (scheduled)"]
        I1["Reporting Agent<br/>weekly + monthly"]
        I2["Capacity Agent<br/>daily forecast"]
        I3["Availability Agent<br/>monitoring + DR tests"]
        I4["Feedback Agent<br/>post-ticket sentiment"]
        I5["Supplier Agent<br/>vendor ticket bridge"]
        I6["Portfolio Agent<br/>usage analysis"]
        I7["Optimization Agent<br/>weekly human-ticket audit"]
    end
```

## 3. Data Model

One database, `serv8`. Ten domains, one schema each. Every tenant table is
env-scoped with RLS forced. Cross-schema reads are declared in each service's
`service-registration.json` `cross_schema_grants`; there is no blanket grant.

### Database-level ER overview

```mermaid
erDiagram
    CATALOG_ITEMS ||--o{ SERVICE_LEVELS : "covered by"
    SERVICE_LEVELS ||--o{ SLA_LEVELS : "escalates via"
    CATALOG_ITEMS ||--o{ TICKETS : "requested for"
    CATALOG_ITEMS ||--o{ CIs : "realised by"
    TICKETS }o--o| PROBLEMS : "clustered into"
    PROBLEMS ||--o{ KNOWN_ERRORS : "documented as"
    CIs ||--o{ CI_EDGES : "source of"
    CIs ||--o{ CI_EDGES : "target of"
    CI_EDGES }o--o| CHANGES : "blast radius of"
    CHANGES ||--o{ RELEASES : "delivered by"
    TICKETS ||--o{ SECURITY_INCIDENTS : "escalates to"
    SUPPLIERS ||--o{ SERVICE_LEVELS : "underpins"
    CUSTOMER_GROUPS ||--o{ CUSTOMERS : "contains"
    CUSTOMERS ||--o{ TICKETS : "raises"
    PROCESSES ||--o{ PROCESS_OWNERS : "owned by"
    PROCESSES ||--o{ AGENT_BINDINGS : "executed by"
    AGENT_BINDINGS ||--o{ RISK_CLASSES : "gates"
    IMPROVEMENT_ENTRIES }o--o| PROCESSES : "improves"
```

### Per-schema ownership

| Schema | Owning service | Tables | RLS tier |
|---|---|---|---|
| `catalog` | Serv8:Catalog | `catalogue_items`, `service_levels`, `service_targets`, `sla_levels`, `sla_level_criteria`, `sla_level_actions`, `sla_selection_rules`, `sla_rule_criteria`, `calendars`, `calendar_segments`, `holidays`, `calendar_holidays`, `catalogue_workflows` | env-scoped |
| `ticket` | Serv8:Ticket | `tickets`, `ticket_states`, `ticket_messages`, `ticket_links`, `ticket_channels`, `requester_addresses`, `major_incidents`, `request_items` | env-scoped, holder-scoped for requester-visible rows |
| `problem` | Serv8:Problem | `problems`, `known_errors`, `problem_incident_links`, `clusters`, `incident_embeddings` | env-scoped |
| `cmdb` | Serv8:CMDB | `cis`, `ci_edges`, `ci_attributes`, `discovery_runs`, `drift_findings`, `blast_cache` | env-scoped |
| `change` | Serv8:Change | `changes`, `change_approvals`, `blast_radius`, `releases`, `deployments`, `health_checks` | env-scoped |
| `secops` | Serv8:SecOps | `security_incidents`, `security_tasks`, `containment_actions`, `revocations`, `siem_signals` | env-scoped |
| `ops` | Serv8:Ops | `availability_targets`, `dr_tests`, `capacity_metrics`, `capacity_forecasts`, `sla_breach_risk`, `reports`, `signal_ingest` | env-scoped |
| `supplier` | Serv8:Supplier | `suppliers`, `supplier_contracts`, `vendor_tickets`, `customer_groups`, `customers`, `communication_preferences`, `feedback` | env-scoped |
| `csi` | Serv8:CSI | `improvement_entries`, `optimisation_findings`, `finding_evidence` | env-scoped |
| `agent` | Serv8:Agent | `processes`, `process_owners`, `agent_bindings`, `risk_classes`, `autonomy_history`, `gate_decisions` | env-scoped |

Every schema also carries its own `outbox` and `audit_journal` table (the
platform's local-outbox and local-journal pattern).

### State machines

**Ticket lifecycle.** The state set is closed; transitions are enforced in the
domain layer and refused rather than coerced.

```mermaid
stateDiagram-v2
    [*] --> new
    new --> triaged: classify + assign
    new --> rejected: not a service request
    triaged --> in_progress: work started
    triaged --> awaiting_customer: info requested
    awaiting_customer --> in_progress: customer replied
    in_progress --> pending_change: change required
    pending_change --> in_progress: change completed
    in_progress --> resolved: fix applied
    resolved --> closed: confirmed (auto after 5d)
    resolved --> reopened: recurrence within window
    reopened --> in_progress
    in_progress --> major: major-incident declared
    major --> in_progress: stabilised
    closed --> [*]
    rejected --> [*]
```

**Change lifecycle.** Standard, normal, and emergency are types, not states;
all three share one state machine with different gate requirements.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> submitted: change owner submits
    submitted --> assessed: risk agent computes blast radius
    assessed --> cab_review: normal or emergency
    assessed --> approved: standard, low risk, auto
    cab_review --> approved: CAB approves
    cab_review --> rejected: CAB rejects
    approved --> scheduled: window assigned
    scheduled --> implementing: deployment starts
    implementing --> verifying: deployment complete
    verifying --> completed: health checks pass
    verifying --> rolled_back: health checks fail
    rolled_back --> [*]
    completed --> [*]
    rejected --> [*]
```

**Autonomy promotion.** One-way ladder, each step an owner decision; demotion
is immediate.

```mermaid
stateDiagram-v2
    [*] --> shadow
    shadow --> advise: owner promotes
    advise --> execute_gated: owner promotes
    execute_gated --> execute_auto: owner promotes
    execute_auto --> execute_gated: owner demotes
    execute_gated --> advise: owner demotes
    advise --> shadow: owner demotes
    shadow --> suspended: owner suspends
    execute_auto --> suspended: owner suspends or gate trip
    suspended --> shadow: reinstated at shadow
```

## 4. API Surface

Endpoint families are per service. The vertical-level contract is the *shape*
every service follows: three audiences, one authorization gate each, and a
declared set of emitted events.

### Audience grouping and gates

| Prefix | Audience | Gate |
|---|---|---|
| `/v1/...` | Users via BFF; agents via M2M | Shield policy on `serv8:{service}:{resource}:{action}`, RLS context from token |
| `/v1/internal/...` | Flow proxy-back; agent approval application | M2M scope `serv8:{service}:internal:execute`; never reachable from BFF |
| `/v1/admin/...` | Platform/env administrators, SDUI forms | `serv8:{service}:admin:manage`; RFU POST aliases for update/delete |
| `/v1/admin/ui/{page}` | Sentin8:Dash SDUI host | `serv8:{service}:admin:ui:read` |

### Where the registration contract is declared

Two distinct files, and the split matters because only one of them is
authoritative for each kind of declaration.

| Declaration | Declared in | Applied by |
|---|---|---|
| Service type, binary, subdomain, health path, exposure, start priority, telemetry property, `extra_env` | `{service}/service-registration.json` | `sentin8-cli vertical enroll` (parsed into `VerticalRegistry`/`RegistryService`) |
| Captain catalogue entry (binary, database env var) | `catalog.json` at the vertical root | Sentin8:Captain via `SENTIN8_CAPTAIN_CATALOG_PATHS` |
| Admin scopes, error codes, audit findings, event triggers, schedules, SQL migrations, M2M grants, PostgreSQL roles and their `cross_schema_grants`, policy sets, ReBAC relations, admin UI, service actions, OpenAPI | The service binary's `--print-registration --section=...` output (a `Registration` const in Rust) | `sentin8-cli vertical enroll`, which executes each binary and upserts the emitted sections |

`service-registration.json` does **not** carry admin scopes, event triggers,
schedules, SQL, or cross-schema grants. Those are compile-time `const` slices in
the service's `registration.rs`, emitted from the binary; the `sql_dirs` JSON
field is a legacy filesystem fallback that is inert once a service's binary
resolves. A fragment that declared them would be silently ignored, which is why
every service in this vertical keeps the JSON fragment to identity and metadata
only, and the event triggers, scopes, schedules and DDL listed below are declared
in code.

### Vertical event contract

The triggers in the tables below are what each binary emits under
`--section=event_triggers`; the `serv8-agent` and `serv8-ops` schedules likewise
come from `--section=schedules`.

### Vertical endpoint index

| Service | Public families | Emitted events |
|---|---|---|
| `catalog` | catalogue items, service levels, service targets, escalation rule sets, SLA selection rules, calendars, holidays, request workflows | `serv8:catalog:item:created` / `:updated` / `:retired`, `serv8:catalog:sla:changed` |
| `ticket` | tickets, messages, links, channels, major incidents, request items | `serv8:ticket:incident:created` / `:updated` / `:resolved` / `:closed`, `serv8:ticket:incident:major_declared`, `serv8:ticket:request:fulfilled` |
| `problem` | problems, known errors, clusters | `serv8:problem:problem:created` / `:resolved`, `serv8:problem:known_error:published` |
| `cmdb` | CIs, edges, attributes, discovery runs, drift findings | `serv8:cmdb:ci:created` / `:updated` / `:retired`, `serv8:cmdb:edge:changed`, `serv8:cmdb:drift:detected` |
| `change` | changes, approvals, blast radius, releases, deployments, health checks | `serv8:change:change:submitted` / `:approved` / `:completed` / `:rolled_back`, `serv8:change:release:deployed` |
| `secops` | security incidents, tasks, containment actions, revocations | `serv8:secops:incident:confirmed`, `serv8:secops:incident:resolved`, `serv8:secops:containment:applied` |
| `ops` | availability targets, DR tests, capacity metrics, forecasts, breach risk, reports | `serv8:ops:sla:breach_risk:raised`, `serv8:ops:availability:target_missed`, `serv8:ops:capacity:threshold_reached`, `serv8:ops:report:published` |
| `supplier` | suppliers, contracts, vendor tickets, customer groups, customers, feedback | `serv8:supplier:contract:changed`, `serv8:supplier:vendor_ticket:opened`, `serv8:supplier:feedback:received` |
| `csi` | improvement entries, optimisation findings | `serv8:csi:improvement:registered` / `:completed`, `serv8:csi:optimisation:found` |
| `agent` | processes, process owners, agent bindings, risk classes, autonomy changes, gate decisions | `serv8:agent:binding:changed`, `serv8:agent:autonomy:changed`, `serv8:agent:gate:tripped` |
| `mcp` | MCP tool + resource surface (no tables) | none (read-through) |

### The form-time validation plane

Every service that renders a mutable form also exposes a **validation
endpoint** that evaluates declarative form workflows and returns the resulting
field changes, rather than rejecting the submission after the fact. This is a
distinct plane from events and from scheduling, and it exists for a specific
reason: an AI agent composing a tool call is in exactly the position a human is
in when filling a form, and the same rules should constrain both.

```mermaid
sequenceDiagram
    autonumber
    participant U as User or agent
    participant SVC as owning service
    participant FW as form workflow evaluator
    participant CAT as Serv8:Catalog (rules)

    U->>SVC: POST /v1/{resource}/validate {draft fields}
    SVC->>FW: evaluate declared workflows for this resource type
    FW->>CAT: read field constraints + rules
    FW-->>SVC: {allowed_values, forced_values, hidden_fields, errors}
    SVC-->>U: field-level result (no write)
    U->>SVC: POST /v1/{resource} {final fields}
    SVC->>FW: re-evaluate (the final shape must still satisfy)
    SVC-->>U: 201 or 422 with the same field-level detail
```

The properties that make this worth a plane of its own:

| Property | Rule |
|---|---|
| No side effect | Validation never writes; it returns a projection |
| Same rules both sides | The submission path re-evaluates, so a caller that skips `/validate` is still constrained |
| Declarative | Workflows are rows (resource type, criteria, field effects), not code |
| Auditable | A rejected agent tool call records the workflow that rejected it |

The plane is deliberately separate from the event plane and the scheduler: an
event reacts to something that already happened, a schedule acts on a timer, and
this acts on **input that is still being composed**. Conflating it with either
loses the ability to reject a bad value before it becomes a record.

### Consumed events

| Consumer | Events |
|---|---|
| `ticket` | `serv8:problem:known_error:published`, `serv8:ops:sla:breach_risk:raised`, `serv8:change:change:completed`, `sentin8:sys:service:updated` |
| `problem` | `serv8:ticket:incident:closed`, `serv8:ticket:incident:major_declared` |
| `cmdb` | `serv8:change:release:deployed`, `serv8:ticket:incident:resolved` |
| `change` | `serv8:cmdb:edge:changed`, `serv8:cmdb:ci:changed` |
| `ops` | all ticket families, `serv8:change:release:deployed`, `serv8:cmdb:ci:changed` |
| `csi` | `serv8:ticket:incident:closed`, `serv8:change:change:completed`, `serv8:ops:report:published` |
| `supplier` | `serv8:ticket:incident:created` (vendor-caused correlation) |
| `agent` | `sentin8:sys:service:updated` (env-init) |

### The MCP surface

`Serv8:MCP` holds no tables and no state. Every MCP tool and resource maps to an
existing public endpoint on an owning service, called with the agent's own
identity so the Shield decision and the audit entry are the same ones a human
call would produce.

```mermaid
sequenceDiagram
    autonumber
    participant C as MCP client<br/>(external agent runtime)
    participant MCP as Serv8:MCP
    participant OW as owning service
    participant SH as Shield policy
    participant BUS as Sentin8:Bus
    participant SYS as Sentin8:Sys

    C->>MCP: tools/call read_incident {id}
    MCP->>MCP: validate args against tool schema
    MCP->>OW: GET /v1/incidents/{id} (M2M token, caller's identity)
    OW->>SH: authorize serv8:ticket:incident:read
    SH-->>OW: allow (roles resolved live)
    OW->>OW: set RLS context, query own schema
    OW-->>MCP: incident row
    MCP-->>C: MCP result
    OW->>SYS: POST /v1/audit (MCP-originated read recorded)
    Note over MCP: write tools pass the same domain gate -<br/>a write tool cannot bypass autonomy
```

## 5. Cross-Cutting Concerns

**Authentication and token verification.** Every service verifies
Sentin8:Auth-issued tokens: issuer, signature, expiry, audience, token type.
Agents present cert-bound M2M tokens (`token_tp: m2m`, RFC 8705 `cnf`) sourced
through the shared `sentin8-m2m` crate, one DCR-registered client per agent
workload. No service mints a token.

**Tenant resolution and RLS context.** serv8 is **multi-tenant and
multi-environment**. The tenant key is the environment (`env_id`), which the
platform declares globally unique and as the **sole tenant key**
(`sentin8-sdk/core/middleware/src/lib.rs`: "`env_id` claim - environment UUID
(globally unique, sole tenant key)"). One organisation can therefore operate
several environments - production, staging, a per-region environment, a per-
subsidiary environment - and each is a separate tenant whose records never
interleave.

The `sentin8-tls` library injects the `X-Sentin8-*` context headers; the service
resolves `org_id` and `env_id` from the verified token and sets the tenant
context on the same pooled connection the data query runs on
(`set_tenant_context` is awaited; a non-awaited call is the documented RLS
failure mode).

**What multi-tenancy constrains in this design.** These are consequences, not
preferences:

| Constraint | Consequence |
|---|---|
| `env_id` is the sole tenant key | Every table carries `env_id`; every unique constraint is scoped to it; there is no table keyed only by a business code |
| One org, many environments | A catalogue, a calendar set, and an SLA rule set exist **per environment**. Copying a configuration between environments is an explicit export/import, never a shared row |
| A token names exactly one environment | A request can never span two environments. A cross-environment report is a fan-out over separate authorized reads, not a join |
| Agent identity is per environment | An agent's binding, autonomy level, and gate decisions belong to one environment. An agent promoted in staging is a different binding from the same agent in production |
| Audit is per environment | The journal and the ingest call carry `env_id`; an auditor's view is environment-scoped |
| Calendars and holidays are tenant data | Two customers on the same platform do not share a holiday calendar by accident |

**Cross-environment reads are an authorization decision, not a query.** When an
endpoint accepts a target `env_id`, the caller must hold a role in that
environment, resolved live by Shield. There is no org-wide bypass, and a report
that spans environments enumerates the authorized environments first and issues
one read per environment.

**Authorization.** Shield decides, against roles resolved live from
Sentin8:Auth. The JWT `scope` claim is a pre-filter and an RLS feed, never the
decision. No handler contains a scope comparison as its authority check.

**Least privilege for agents (BR-ISM-01).** Three independent bounds intersect:
the M2M client's granted scopes, the `ai.agent_tools` allowlist on the platform
side, and the serv8 binding's autonomy level and risk-class allowlist. Adding an
agent capability requires all three to widen, and each widening is an audited
owner decision.

**Audit (BR-GOV-02).** Each service writes a local `{schema}.audit_journal` row
in the same transaction as the domain change where possible, then pushes to
`POST /v1/audit` with its M2M token. Sys stamps the `service` from the verified
`client_id`. A Sys outage buffers in the journal; audit is never dropped.
Agent-side decisions live on the platform side (`ai.runs`, `ai.tool_calls`) and
are correlated to serv8 records by `correlation_id` = the serv8 record id.

**Idempotency.** Every mutating endpoint accepts an `Idempotency-Key`. Every
published event carries one, derived from the outbox row id, and every consumer
dedupes on it. At-least-once delivery plus idempotent consumers yields
effectively-once.

**Human-in-the-loop (BR-GOV-03).** Three gate classes, all evaluated in the
domain service: confidence below the binding's threshold, spend above the
binding's threshold, and risk class in the binding's gated set. A gate produces
an `awaiting_approval` state plus a Flow approval task; the approver must hold
the process-owner role for the process the binding belongs to.

**Graceful drain.** Every service drains on `upgrade-instance`: stop accepting
new connections, finish in-flight requests within the drain window, flush the
outbox relay, close the pool.

**TLS posture.** In-process TLS through `sentin8-tls`, post-quantum exclusive
(X25519MLKEM768 / ML-DSA-65). No classical fallback, no
`danger_accept_invalid_certs`.

## 6. Failure Modes & Recovery

**Bus unavailable.** The outbox row is committed with the domain change, so
nothing is lost. The relay retries with bounded exponential backoff; the row
stays until acked. Downstream consumers are late, not wrong. Once the relay
window is exceeded, the row is flagged and surfaced on the service health page
rather than dropped.

```mermaid
flowchart TD
    A["domain write commits"] --> B["outbox row committed<br/>(same tx)"]
    B --> C{"relay: produce to Bus"}
    C -->|200| D["mark row relayed"]
    C -->|"5xx / timeout"| E["backoff: 1s, 2s, 4s, ... capped 60s"]
    E --> C
    C -->|"age > 10m"| F["row flagged stale<br/>health page + audit warning"]
    F --> C
    D --> G["consumer SSE + ACK"]
    G -->|"handler error"| H["no ACK; redelivered"]
    H --> G
    G -->|"retry budget exhausted"| I["DLQ"]
    I -->|"operator replay"| G
```

**Flow unavailable at a gate.** The domain write has already been refused with
`awaiting_approval` and an approval row written locally. If Flow cannot be
reached, the approval task creation is retried by the same relay discipline; the
record sits in `awaiting_approval` and does not advance. There is no path where
a gated write proceeds without an approval.

**AI plane unavailable.** Agents stop producing runs; humans continue to work
normally. The vertical is a system of record first, so an AI outage degrades
automation, never service delivery. Denormalised fields (deadlines, blast
radius) keep their last computed values and carry a `computed_at` stamp so a
stale value is visible.

**Confidence gate with no score.** BR-GOV-03 gates on a confidence score. If the
platform run record carries no score, the gate is treated as tripped (fail
closed) - an agent does not earn write access by omitting its confidence.

**Sys audit ingest unavailable.** The journal keeps the rows; the pusher retries.
Journal retention is bounded by the service's retention policy and the pusher
reports lag on the health page.

**Pool saturation.** Every pool is capped at 3 connections
(`sentin8_config::pg_pool::connect`). A saturated pool returns a fast 503 from
the readiness probe rather than queueing inside a handler; Captain then routes
elsewhere or restarts.

**Credential rotation.** M2M credentials and JWKS rotate; services fetch JWKS on
a TTL cache and re-fetch on an unknown `kid`. A rotation never requires a
restart.

**Crash mid-transaction.** The transaction rolls back; the outbox row and the
audit journal row roll back with it. The agent run on the platform side records
an error stop reason. Nothing is half-applied by construction: the domain
change, the outbox row, and the journal row commit together or not at all.

## 7. Concurrency & Performance Model

```mermaid
graph LR
    subgraph proc["service process"]
        L["axum listener"]
        P["capped pool<br/>max 3 conns"]
        R["outbox relay task"]
        CC["consumer group task"]
        AU["audit pusher task"]
        JB["cron-driven job tasks"]
        MC["membus cache<br/>TTL + newest-wins"]
    end
    L --> P
    R --> P
    CC --> P
    AU --> P
    JB --> P
    L --> MC
    CC --> MC
```

- **Task layout.** One relay task, one consumer task per consumer group, one
  audit pusher, and one task per scheduled job. No request handler spawns
  background work; anything deferred goes to the outbox or to Cron.
- **Locking.** No advisory locks on the request path. Serialisation is
  structural: unique constraints express the invariant (one open major incident
  per catalogue item, one change per release step), and a violation returns 409.
- **Hot paths and caches.** The CMDB blast-radius traversal and the catalogue
  resolution are the two graph-shaped paths. Both serve from local state:
  blast radius is stored, and catalogue resolution is a membus-cached read
  refreshed on `catalog:item:*` events. Neither calls another service inside a
  handler.
- **Backpressure.** The consumer processes a bounded batch per poll and only
  ACKs what it committed. A slow downstream slows the consumer group, not the
  database. The relay has a bounded in-flight window per cycle.
- **Scheduled jobs.** SLA scan (1 minute), discovery sync (15 minutes),
  capacity forecast (daily), reporting (weekly and monthly), optimisation scan
  (weekly), DR test scheduling (per target). Jobs are invoked through Cron
  hitting the agent plane or the service's own scheduled entry, never an
  in-process timer, so the schedule survives a restart.

## 8. Invariants, Insecure-Defaults Rejected, Unsafe Rationale

1. **A process cannot exist without a human owner.** `agent.agent_bindings`
   references `agent.process_owners` with a non-nullable owner; enrollment
   refuses an agent bound to an ownerless process.
2. **An agent is never a process owner.** The owner column references a user
   subject, and the enrollment path rejects a subject that authenticates only as
   an M2M workload.
3. **Autonomy promotion is one-way and attested.** Each promotion writes an
   `autonomy_history` row carrying the promoting owner, the timestamp, and the
   evidence reference. There is no bulk promotion and no time-based promotion.
4. **A gate that cannot evaluate trips.** Missing confidence, missing spend
   value, or an unresolvable risk class all resolve to `awaiting_approval`, never
   to allow.
5. **Every tenant table is RLS-forced.** `ENABLE` and `FORCE ROW LEVEL
   SECURITY`; the policy matches `env_id`; every handler also carries an explicit
   `WHERE env_id`.
6. **`env_id` is the only tenant key.** Every table carries it, every unique
   constraint is scoped by it, and no table is keyed by a business code alone.
   A record without an `env_id` cannot exist; a query without one is a defect.
7. **No request spans two environments.** A token names exactly one. A cross-
   environment operation is a fan-out over separately authorized reads, each
   with its own tenant context, never a single query over two keys.
8. **Configuration is per environment.** A catalogue, its commitments, its
   targets, its escalation rule sets, and its calendars belong to one
   environment. A promotion to another environment is an export/import that
   creates new rows, never a shared record and never a `env_id` update.
9. **Agent authority is per environment.** A binding, its autonomy level, its
   prompt binding, and its gate ledger are scoped to one `env_id`. Promoting an
   agent in one environment has no effect in another.
10. **One writer per table.** No cross-schema write, at all. A cross-service need
    resolves membus -> bus -> owner API.
11. **Denormalised fields have one writer each.** Ticket deadlines: SLA Monitor
   only. Blast radius: change-risk path only. Discovery observed state:
   discovery path only. A handler that writes a denormalised field it does not
   own is a defect.
12. **Events are self-contained.** A consumer acts from the envelope. A published
   event that forces a callback to a private endpoint is a defect.
13. **No service holds a platform-database connection.** The `serv8` database is
   the only one reachable, through the service's own role.
14. **MCP holds no state.** A tool that needs persisted state calls the owning
    service; the MCP process never grows a table.
15. **Shadow mode has no write scopes.** The enforcement is capability-based:
    a shadow binding's M2M client is not granted write scopes, so a code path
    that tried to write would fail at authorization, not at a UI toggle.
16. **Insecure defaults rejected.** No default owner, no default autonomy above
    `shadow`, no default approval bypass, no default cross-schema grant, no
    default-open RLS.

No `unsafe` code is expected anywhere in this vertical. If a crate needs it,
the block documents its soundness argument inline and the invariant list here
gains the corresponding entry.

## 9. Testing Strategy

```mermaid
graph TD
    E2E["E2E (Playwright, UI + BFF proxy only)<br/>triage-to-resolution, change gate,<br/>owner promotion, MCP read tool"]
    INT["Integration (per service, live DB)<br/>RLS isolation, outbox relay,<br/>consumer idempotency, gate decisions"]
    DRIFT["Drift (schema + registration)<br/>tables vs DESIGN.md,<br/>service-registration vs code"]
    UNIT["Unit (pure domain)<br/>state machines, blast-radius traversal,<br/>breach-probability math, schema validation"]
    UNIT --> DRIFT
    DRIFT --> INT
    INT --> E2E
```

| Layer | Owns | Deliberately not tested here |
|---|---|---|
| Unit | State transitions, graph traversal, probability math, tool input schemas | Anything requiring a database or a token |
| Drift | Table/column parity with `DESIGN.md`; registration JSON parity with code | Behaviour |
| Integration | RLS isolation between envs, outbox durability, consumer dedupe, gate refuse-allow matrix | Browser flows |
| E2E | Real user flows through the UI and BFF proxy only | Anything set up by direct SQL (forbidden) |

E2E tests acquire every permission through real flows (sign-up, org and env
creation, role assignment) and never use `psql`. If a required setup step has
no API, the API is added rather than the test worked around.

The E2E suite is its own repository, `serv8-e2e` (Playwright + TypeScript). Its
scenario catalogue - 19 groups covering all eleven services and all five apps -
lives in `serv8-e2e/docs/SCENARIOS.md`, and `serv8-e2e/scripts/guard-no-backdoor.ts`
fails the build when any spec reaches past the UI/BFF proxy. The group Makefile
drives it with `make e2e`.

## 10. Open Questions

- **pgvector index strategy.** HNSW versus IVFFlat for the known-error and
  incident clustering paths, and whether clustering runs at ticket close or on
  a schedule. Changes the freshness guarantee stated in the PM section of
  `BUSINESS.md`.
- **Cross-vertical CI discovery.** A CI that is a platform service has no
  discovery feed. Closing this needs a platform-side owner API, not a serv8
  change.
- **Catalogue divergence for managed service providers.** Now that tenancy is
explicitly per environment, a managed-service-provider shape (one catalogue per
customer inside one environment, rather than one per environment) is a distinct
question rather than an unmodelled gap. It would add a scope dimension above the
catalogue item.
- **Cross-environment reporting.** An organisation running several environments
wants one report across them. The design supports it as a fan-out over
authorized environments; whether serv8 should own that aggregation or leave it
to a caller is unresolved.
- **Blast-radius freshness bound.** The stored radius is invalidated by CMDB
events; a formal staleness bound (max age before a change must be re-assessed)
is not yet defined as an invariant.
- **Agent-to-agent context handoff.** Triage handing a cluster to the Problem
agent is an event with a payload. Sharing run context is deliberately not
modelled.
- **Delegation depth.** A parked gate can now be delegated with an expiry. Whether
a delegatee may delegate again (bounded chains) is not modelled; today a chain is
one hop.
