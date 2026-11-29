# serv8 - Business Requirements & Functionality

> Audience: product owners, business analysts, and anyone evaluating what
> serv8 **does for the business**. For architecture read `README.md`; for
> wire-level detail read `DESIGN.md`.

## 1. Business Purpose

serv8 gives an IT organisation a service management system that AI agents can
actually operate, under human accountability.

- **Every process has a named human owner.** The organisation can answer "who is
  accountable for Incident Management" from the system, not from a slide. Agents
  are executors; they are never the owner.
- **Automation is auditable.** Every agent decision is recorded with its input,
  its retrieved context, its confidence, the actions it took, and its output. An
  auditor can reconstruct why a ticket was closed or a change was approved.
- **Risky actions stop for a human.** Confidence below a threshold, spend above a
  threshold, or a high-risk production action all require a human approval before
  the write happens.
- **The domain is queryable and machine-readable.** Services, contracts,
  tickets, assets, and their dependencies live in one structured store exposed
  through a stable API and an MCP surface, so agents reason over real data
  instead of screen-scraping a form.
- **New automation earns its trust.** No agent starts with write access. It
  starts in shadow mode, and a human owner promotes it one step at a time.
- **The business outcome is workload reduction.** The operational processes
  target a 70 to 90 percent reduction in manual handling for standard requests
  and routine triage, with humans spending their time on the exceptions, the
  approvals, and the improvement work.

## 2. Business Scope (What the Extension Provides)

| Capability area | What the business gets |
|---|---|
| Service catalogue | A single machine-readable register of live, pipeline, and retired services, each with an owner, eligibility rules, and the request workflow it fronts |
| Service levels | Customer SLAs, internal OLAs, and supplier underpinning contracts attached to catalogue items, each with its time targets, its escalation rules, and a shared calendar |
| Service reporting | Scheduled standard reports plus plain-language executive summaries covering SLA performance, major incidents, and automation rates |
| Availability and continuity | Documented availability targets, RTO and RPO per critical service, runbook execution records, and verified backup restore tests |
| Capacity | Utilisation tracking across compute, storage, and SaaS licences, with forward forecasts that produce scaling or procurement requests |
| Customer relationship | Customer groups, contacts, communication preferences, post-ticket sentiment, and quarterly review inputs |
| Supplier management | A supplier register linked to underpinning contracts and support APIs, plus automated vendor ticket tracking |
| Incident and service request | Omnichannel intake, classification, priority assignment, standard request fulfilment, and major incident handling |
| Problem management | Recurring-incident clustering, problem records, and a known error database queried automatically during triage |
| Configuration management | A live CMDB of configuration items and their dependencies, continuously reconciled against discovery sources, with drift flagged |
| Change management | Standard, normal, and emergency changes, with AI-computed blast radius and risk briefs, and human CAB approval where required |
| Release and deployment | Deployment records linked to approved changes, with post-deployment verification and automatic rollback or incident creation |
| Information security | Security incident handling, containment actions, token revocation, and least-privilege operation for every agent |
| Continual improvement | An improvement register with owners and expected return, plus weekly analysis of human-resolved tickets to find the next automation candidate |
| Governance | Process owners, agent bindings, autonomy levels, risk classes, approval gates, and the decision trail |
| MCP surface | The same system of record reachable by external agent runtimes through a governed tool interface |
| Governed MCP exposure | The MCP listener is off until enabled per environment, answers only at declared hostnames from same-origin callers, accepts only declared credential types, and separates drafting a reply from sending it |
| Form-time validation | Declarative rules that constrain a record while it is being composed, shared by human forms and agent tool calls |
| Multi-tenant isolation | One organisation can run several environments, and no record, report, or agent authority crosses between them by accident |

### Multi-tenancy and multi-environment

The organisation may run several **environments** - production, staging, a
per-region or per-subsidiary environment - and each is a separate tenant. The
tenant key is the environment, which the platform guarantees globally unique.

| Business consequence | Rule |
|---|---|
| Isolation | Records, calendars, catalogues, commitments, rule sets, and agent authority belong to one environment. There is no shared configuration row |
| No accidental crossover | A request names exactly one environment. Anything that spans environments is several separately authorized reads reported together |
| Configuration promotion | Moving a catalogue or SLA design from staging to production is an explicit export and import that creates new records, so a change in one environment cannot silently alter another |
| Agent authority is local | An agent promoted in staging is a different grant from the same agent in production. Trust does not travel |
| Audit scope | An auditor sees one environment's decision trail unless separately authorized for another |
| Holidays and calendars | Two customers on the same platform do not share a holiday calendar by accident |

### What the extension does not own (business boundary)

| Concern | Owned by |
|---|---|
| Who a person is, and what they may do | Sentin8:Auth (identity and roles) |
| Organisation and environment provisioning | Sentin8:Sys |
| Audit storage of record | Sentin8:Sys (audit ingest) |
| Message durability and delivery | Sentin8:Bus |
| Multi-step workflow execution and approval tasks | Sentin8:Flow |
| Scheduling | Sentin8:Cron |
| Model inference, agent runs, tool dispatch | Sentin8:AI |
| Browser session and token custody | Sentin8:BFF |
| File and artifact storage | Sentin8:Storage |

## 3. Business Capabilities

### 3.1 Service portfolio and service levels

| Capability | Business rule |
|---|---|
| Register a service | A catalogue item carries a lifecycle state (pipeline, live, retired), an owning group, an eligibility rule, and one request workflow binding. A service may itself carry business-process context through CI linkage, but the catalogue does not model the process graph |
| Retire a service | Retirement is a state, never a delete. Open tickets, live CIs, and active contracts must be resolved or re-pointed first |
| Attach a contract | A service level is one of SLA (customer), OLA (internal team), or UC (supplier). It attaches to a catalogue item, not to a customer |
| Define targets | A commitment is separated from its numbers: an SLA references a set of targets, each keyed by metric (time to own, time to update, or time to resolve), request type (incident or service request), and priority. A target's unit is minute, hour, day, or month, and a day or month target is measured in whole working days rather than elapsed hours |
| Define escalation | An escalation level is an offset plus a criteria set plus an action set, not a single threshold. A level expresses *when* it fires as conditions over ticket fields (equality, text, pattern, hierarchy, presence, dates) combined by AND or OR, and *what it does* as actions (reassign to a person, group, or supplier; add an observer; add a requester; notify; remind; set SLA status). The number of levels is unbounded |
| Select the commitment | Which contract applies to a ticket is resolved by ordered selection rules ending in an optional unconditional fallback, not by the catalogue item alone. The rule that matched is recorded on the ticket |
| Calendars | Working time is a shared calendar object: per-day segments (so a split shift works) plus a holiday set, where a holiday may recur annually and may be imported from an external calendar feed |
| Three commitments per ticket | A first-response promise, an update promise, and a resolution promise are independent. The update promise restarts on every agent reply; each commitment may be absent, and an absent one is distinct from a zero deadline |
| Pause the clock | The SLA clock stops while the ticket waits on the requester and resumes when they reply; accumulated pending time is excluded from every deadline and breach computation |
| Exempt states | A ticket state may be declared exempt from SLA. While a ticket sits in such a state no clock runs, so "on hold by agreement" does not manufacture a breach |
| Reopen resets | Reopening restarts the resolution clock from the reopen instant and clears a deadline that has already passed, rather than carrying a permanent breach |
| Escalation is visible | An escalated ticket is in an escalated state, visible in the queue - not merely a ticket that received a notification |
| Portfolio recommendation | The Portfolio agent analyses usage and ticket volume and recommends retiring an underused service or creating a new catalogue item; the recommendation is advisory only |

### 3.2 Demand, reporting, and continuity

| Capability | Business rule |
|---|---|
| Scheduled reporting | Standard reports are produced on a declared cadence from platform telemetry, never hand-assembled |
| Executive summary | The Reporting agent writes the plain-language narrative over a published report; the numbers are the report's, the prose is the agent's |
| Availability targets | Every critical service declares an availability target, an RTO, and an RPO |
| DR verification | A backup or failover test is only counted as passed when the restore is verified, and the verification is recorded with evidence |
| Capacity thresholds | Utilisation is tracked against declared thresholds; crossing a threshold raises a capacity finding rather than waiting for exhaustion |
| Capacity forecast | The Capacity agent forecasts time to exhaustion and drafts the scaling or procurement request before the limit is reached |

### 3.3 Customers and suppliers

| Capability | Business rule |
|---|---|
| Customer register | Customer groups, key contacts, and communication preferences are recorded so communication is routed correctly and lawfully |
| Feedback | Post-ticket sentiment is analysed; a dissatisfied outcome is flagged to the responsible manager, never silently closed |
| Supplier register | Each supplier links to its underpinning contracts and its support channel (API or email) |
| Vendor ticket bridge | When an incident is attributable to a supplier, a vendor ticket is opened on the supplier's channel and tracked against the internal incident |

### 3.4 Incident and service request

| Capability | Business rule |
|---|---|
| Omnichannel intake | Slack, Teams, email, phone, the portal, and the API normalise into one ticket model; the channel is recorded as a declared value plus free detail, the semantics are not |
| Requester identity | One person may have several addresses; the ticket records which address it arrived on, so a second address from the same person is recognised rather than treated as a stranger |
| Triage | Every inbound item is classified as incident or service request and given a priority, urgency, impact, and catalogue item before a human sees it, unless confidence is too low |
| Known-error shortcut | Triage consults the known error database first; a match offers the documented workaround |
| Standard fulfilment | Approved standard requests (access, software, password reset) are executed by the Resolver agent against the declared provider, within its scope |
| SLA awareness | Every ticket carries its first-response, update, and resolution deadlines, each derived from its own commitment and the target for its own priority, written by one owner |
| Clock pause | While the ticket waits on the requester the clock stops; the pending interval is accumulated and excluded from all deadline arithmetic |
| Breach watch | The ticket's "about to breach" figure is the earliest live clock, so whichever promise is closest decides the escalation |
| Pre-emptive escalation | When breach probability crosses the threshold for any live commitment, the ticket is escalated or priority-boosted before the breach, not after |
| Major incident | A multi-user spike is detected, a major incident is declared, a war-room channel is created, and a status update is drafted for human approval |
| Closure | A resolution becomes closed after confirmation or after the declared auto-close window; a recurrence inside the window reopens it and restarts its resolution clock |

### 3.5 Problem and configuration

| Capability | Business rule |
|---|---|
| Recurrence clustering | Closed and open incidents are embedded and clustered; a cluster past the recurrence threshold produces a problem candidate |
| Known error | A problem with an identified cause and a workaround publishes a known error that triage can apply automatically |
| CMDB record | Every configuration item is one of the declared classes (server, application, API, database, network, service) with typed attributes |
| Dependency graph | CI relationships are typed, directed edges with a pass-through flag so a transparent hop does not fragment a path |
| Discovery reconciliation | A discovery run writes the observed state; the recorded state is only changed by an explicit reconciliation decision, and the delta is a drift finding |
| Unauthorised asset | An observed asset with no recorded counterpart is flagged as unauthorised, and an asset that changed outside an approved change is flagged as drifted |

### 3.6 Change, release, and security

| Capability | Business rule |
|---|---|
| Change classification | Standard changes are pre-approved; normal changes require assessment; emergency changes follow the normal gate with an expedited path |
| Blast radius | The change's proposed target CIs are traversed upstream and downstream; the result is stored with the CMDB revision it was computed against |
| Risk brief | The Change Risk agent produces a written risk brief for the CAB; a low-risk standard change may be auto-approved |
| CAB decision | A normal change reaches approval only through a recorded human CAB decision; an agent never approves its own change |
| Release linkage | A deployment record must reference an approved change; a deployment without one is refused |
| Post-deploy verification | The Release agent verifies declared health checks after a deployment and triggers rollback or raises an incident when they fail |
| Least privilege | Every agent operates under a certificate-bound machine identity with an explicit scope allowlist; three independent bounds must all widen to grant a new capability |
| Security incident | A security incident has its own lifecycle and its own containment and revocation actions; it escalates to a human security analyst on confirmation |
| Worked as tasks | An incident is progressed by completing assignable tasks, each with a state and an owner, not by a single edit |
| Resolution verdict | A case is concluded with a verdict: true positive, false positive, indeterminate, other, or duplicated. The state says where the case is; the verdict says what it turned out to be |
| False positive is a result | A false positive is a valid, countable outcome, because the false-positive rate is what tunes detection |
| Containment | Isolation of an endpoint, revocation of a token, and disabling of an account are gated actions with recorded approval |

### 3.7 Continual improvement and governance

| Capability | Business rule |
|---|---|
| Improvement register | Every improvement entry has a named owner, an expected benefit, and a status; an entry with no owner is not accepted |
| Optimisation scan | Human-resolved tickets are analysed weekly for repetitive work; the output is a draft runbook or a draft agent skill, never a silent automation |
| Process owner | Each of the fourteen processes has exactly one named human owner recorded in the system |
| Agent binding | An agent is bound to a process and therefore to its owner, and declares an autonomy level and a gated risk-class set |
| Autonomy promotion | Promotion is one step at a time, decided by the owner, recorded with evidence; demotion is immediate |
| Approval gate | A gated action parks the record in an awaiting-approval state and requires the process owner's decision |
| Gate hand-off | A parked gate is offered to a group, claimed by one person, and may be delegated with an expiry or suspended with a reason. It carries a decision deadline, so an ageing gate is visible rather than merely old |
| Form-time rules | A record's form is constrained while it is being filled, not only on submission, so an agent composing a tool call is held to the same rules as a human filling the form |
| Gate hand-off | A parked gate is offered to a group, claimed by one person, optionally delegated with an expiry or suspended with a reason. It carries a decision deadline, so an ageing gate is visible |
| Form-time rules | A record's form is constrained while it is being filled, not only on submission, so an agent composing a tool call is held to the same rules as a human filling the form |
| Decision trail | Every agent decision records the input, the retrieved context, the confidence, the actions taken, and the outcome |

## 4. Business Events (Outbound)

| Event | Fires when | Business meaning |
|---|---|---|
| `serv8:catalog:item:created` | A catalogue item is registered | A new service exists and may receive tickets |
| `serv8:catalog:item:updated` | Lifecycle, ownership, or eligibility changes | Ticket routing and CI mapping may change |
| `serv8:catalog:item:retired` | A service moves to retired | Consumers must stop routing new demand to it |
| `serv8:catalog:sla:changed` | A contract or escalation level changes | Deadlines on open tickets may need recomputation |
| `serv8:ticket:incident:created` | An incident is logged | Demand entered the system |
| `serv8:ticket:incident:resolved` | A resolution is applied | A fix is in place, service may be restored |
| `serv8:ticket:incident:closed` | An incident reaches closed | Clustering, reporting, and improvement analysis consume this |
| `serv8:ticket:incident:major_declared` | A major incident is declared | Executive and customer communication starts |
| `serv8:ticket:request:fulfilled` | A standard request completes | Automation succeeded on a standard path |
| `serv8:problem:problem:created` | A recurrence cluster becomes a problem | Root cause investigation opens |
| `serv8:problem:known_error:published` | A workaround is published | Triage may apply it automatically |
| `serv8:cmdb:ci:created` / `:updated` / `:retired` | A configuration item changes | Blast radius and availability mapping are affected |
| `serv8:cmdb:drift:detected` | Recorded and observed state diverge | An unauthorised or unmanaged change occurred |
| `serv8:change:change:submitted` | A change enters assessment | Risk evaluation starts |
| `serv8:change:change:approved` | A CAB or auto-approval decision lands | Deployment may proceed |
| `serv8:change:change:completed` | A change finishes verification | Problem, reporting, and improvement consume this |
| `serv8:change:change:rolled_back` | Verification failed and rollback ran | An incident is expected |
| `serv8:change:release:deployed` | A deployment is recorded | Post-deploy verification starts |
| `serv8:secops:incident:confirmed` | A security incident is confirmed | Human security analyst escalation |
| `serv8:secops:containment:applied` | A containment action completed | Affected assets and identities are degraded deliberately |
| `serv8:ops:sla:breach_risk:raised` | Breach probability crosses the threshold | Escalation or priority boost (gated) |
| `serv8:ops:capacity:threshold_reached` | Utilisation crosses a declared threshold | A capacity finding is open |
| `serv8:ops:availability:target_missed` | Availability falls below target | Continuity and reporting are engaged |
| `serv8:ops:report:published` | A standard report is published | Executive summary generation starts |
| `serv8:supplier:vendor_ticket:opened` | A vendor ticket is raised | Third-party dependency is being tracked |
| `serv8:supplier:feedback:received` | Post-ticket sentiment is recorded | Dissatisfaction flagging |
| `serv8:csi:improvement:registered` | An improvement entry is accepted | Improvement tracking |
| `serv8:csi:optimisation:found` | The weekly scan finds a repetitive pattern | A draft automation candidate exists |
| `serv8:agent:autonomy:changed` | An owner promotes or demotes an agent | The effective capability of the automation changed |
| `serv8:agent:gate:tripped` | A gate stopped an action for approval | A human decision is required |

## 5. Business Rules & Invariants

1. Every process has exactly one named human owner; there is no unowned process.
2. An agent is never a process owner; it is always an executor.
3. No agent holds write access below the `execute_gated` autonomy level.
4. A gate that cannot be evaluated fails closed, into approval, never into allow.
5. Autonomy promotion is one step at a time, decided by the owner, and recorded
   with evidence. Demotion is immediate and needs no approval.
6. An agent never approves a gate that exists to check the agent's own work.
7. Every agent decision is reconstructable from the recorded run, the tool
   calls, and the audit entries.
8. Every tenant record is isolated by environment; no query crosses
   environments without an authorization decision that names the target
   environment.
8a. The environment is the sole tenant key: every record carries it, no
    configuration record is shared between environments, and promoting a
    configuration creates new records rather than relinking an existing one.
8b. Agent authority does not travel between environments: a promotion, a binding,
    or a gate ledger belongs to exactly one environment.
9. A service cannot be retired while it still carries open demand or live
   assets; those must be resolved or re-pointed first.
10. A deployment without an approved change is refused.
11. A contract (SLA, OLA, or UC) attaches to a service, never to a person.
12. A commitment holds no time value; the number lives in a target keyed by
    metric, request type, and priority, so the same commitment can promise
    different numbers at different priorities.
13. A ticket carries a response commitment and a resolution commitment
    independently; an absent commitment is recorded as absent, never as zero.
14. The SLA clock is paused if and only if the ticket is waiting on the
    requester, and accumulated pending time is excluded from every deadline and
    breach computation.
15. Escalation levels are unbounded and ordered; a ticket sitting at a level
    cannot skip a level without a recorded decision.
16. Working time comes from a shared calendar with per-day segments and a
    holiday set; a holiday marked perpetual recurs annually.
17. An observation from discovery is not a record change; the delta becomes a
    drift finding until a human or an approved agent reconciliation accepts it.
18. A backup test counts as passed only when a restore was verified.
19. A known error is applied to a new incident only through a documented
    workaround, and its application is recorded on the incident.
20. An improvement entry without a named owner and an expected benefit is not
    accepted into the register.
21. Every event published carries enough information for its consumer to act
    without calling back.
22. Retired, replaced, or failed automation degrades the automation, never the
    system of record: humans can always work the process manually.

## 6. Target-User Roles & Use Cases

| Role | What they do |
|---|---|
| **Process owner** | Owns one or more of the fourteen processes; promotes or demotes the process's agents; approves gated actions; is accountable in an audit |
| **Service owner** | Owns catalogue items; defines their SLAs and OLAs; reviews portfolio recommendations and SLA performance |
| **Service desk agent** | Works triaged tickets, handles exceptions, and confirms resolutions; handles the items the Triage agent could not classify confidently |
| **Major incident manager** | Declares major incidents, approves status page text, and coordinates recovery |
| **CAB member** | Reviews normal and emergency changes, reads the AI risk brief, and records the decision |
| **Change implementer** | Submits changes, links deployments, and executes rollback when verification fails |
| **Security analyst** | Receives confirmed security incidents, approves containment, and owns the security incident record |
| **Problem manager** | Works problem candidates into confirmed problems and known errors |
| **Configuration manager** | Owns the CMDB, reviews drift findings, and decides on reconciliation |
| **Supplier manager** | Owns the supplier register and the vendor ticket relationship |
| **Capacity and availability owner** | Owns targets, reviews forecasts, and raises scaling or DR actions |
| **Continual improvement lead** | Owns the improvement register and prioritises the optimisation backlog |
| **Executive** | Consumes the published service report and the plain-language summary |
| **External agent runtime** | Reaches the system of record through the governed MCP surface, under the same authorization and audit rules as a human |

## 7. KPIs / Success Criteria

| KPI | Target |
|---|---|
| Automation rate on standard service requests | 70 percent or more fulfilled by the Resolver agent without human handling |
| Automation rate on routine triage | 90 percent or more classified and routed without human handling |
| Human-handled exception rate on incidents | Below 30 percent of incident volume |
| Agent confidence coverage | 100 percent of gated decisions carry a recorded confidence score |
| Approval turnaround | Median gated action decided within the declared SLA for its risk class |
| Major incident detection | Multi-user spike detected and declared before any user report in the majority of cases |
| SLA breach prevention | Breach probability flagged early enough to act in the majority of at-risk tickets |
| Change safety | Post-deploy failures detected by verification and rolled back automatically where a health check is declared |
| CMDB accuracy | Drift findings below the declared threshold per discovery cycle |
| Audit completeness | 100 percent of agent decisions reconstructable; zero runs without a decision record |
| Shadow discipline | Every new agent passes shadow and advise before any write scope is granted |
| Owner coverage | 100 percent of the fourteen processes have a named human owner |

## 8. Dependencies & Reliance on Other Services

| Dependency | What serv8 relies on it for | If it is unavailable |
|---|---|---|
| Sentin8:Auth | Identity, token issuance, live role resolution for authorization | No user or agent traffic can be authorized; the vertical is unavailable, which is the correct fail-closed behaviour |
| Sentin8:Sys | Org and env lifecycle, audit ingest, hostname resolution | Audit buffers in the local journal; new environments cannot be provisioned; existing traffic continues |
| Sentin8:Bus | Durable event delivery to downstream processes | Events buffer in the local outbox; consumers are late, nothing is lost |
| Sentin8:Flow | Approval workflows for gated actions | Gated actions park in awaiting-approval and do not advance; humans cannot approve until Flow returns |
| Sentin8:Cron | Scheduling of recurring agent work | Scheduled analysis stops; on-demand and event-driven work continues; last computed values are served with their timestamps |
| Sentin8:AI | Agent runs, tool dispatch, run records | Automation stops; humans continue working the process manually |
| Sentin8:BFF | Client traffic and token custody | Client applications cannot reach the vertical |
| Sentin8:Storage | Attachments, runbook artifacts, evidence | Attachment operations fail; record operations continue |
| Sentin8:Dash | Admin UI rendering | Admin pages unavailable; API operations continue |

The business consequence of the boundary: an AI or orchestration outage reduces
automation and delays approvals. It never takes the system of record offline.

## 9. Acceptance Criteria

23. All fourteen processes are registered with a named human owner, and the
   system refuses to enable an agent bound to an ownerless process.
24. A new agent can be created and operated end to end in shadow mode with no
   write scope, and its recommendations are visible to the owner.
25. Promotion from shadow to advise, and from advise to gated execution, requires
   an owner decision and is recorded with evidence; the promotion path cannot be
   automated.
26. A gated write (low confidence, spend above threshold, high-risk production
   action) parks the record and requires the process owner's approval; an
   unapproved gated write is not observable in the domain.
27. Every agent decision can be reconstructed from the recorded input, context,
   confidence, actions, and output, for any decision in the audit window.
28. Every ticket carries deadlines derived from its own commitments and targets, and the
   pre-breach escalation fires before the deadline in the tested scenarios.
29. A recurring incident cluster produces a problem candidate, and a published
   known error is offered during triage of a new matching incident.
30. A discovery run that finds an unrecorded asset produces an unauthorised-asset
   finding and does not silently create a CI.
31. A normal change reaches approval only through a recorded human CAB decision,
   with an AI risk brief attached and the blast radius recorded against a CMDB
   revision.
32. A deployment without an approved change is refused; a deployment whose
    health checks fail triggers rollback and raises an incident.
33. Every agent operates under a certificate-bound machine identity, and its
    effective capability is the intersection of its scopes, its tool allowlist,
    and its autonomy level.
34. An external MCP client reading the system of record is authorized by the same
    policy as a human and appears in the same audit trail.
35. The improvement register rejects an entry with no owner or no expected
    benefit.
36. With the AI plane stopped, a human can complete triage, resolution, change
    approval, and reporting manually without data loss.
37. No E2E test and no operator procedure requires direct database access to
    establish a business state.

## 10. Open Business Questions

- **Managed service provider shape.** Should one organisation host several
  customer catalogues with overlapping contracts? Today the catalogue is
  per-environment.
- **Approval delegation.** What is the business rule when a process owner is
  unavailable? Delegation with an expiry is not modelled; currently the process
  blocks.
- **Blast radius staleness.** What maximum age of a computed blast radius should
  force re-assessment before a change may proceed?
- **Vendor accountability.** When a supplier causes an incident, is the
  underpinning contract's credit or penalty term applied automatically, or is
  that always a manual commercial decision?
- **Security containment scope.** Which containment actions (network isolation,
  token revocation, account disable) may ever be `execute_auto`, and which must
  always remain gated?
- **Improvement return measurement.** Expected return on an improvement entry is
  recorded, but realised return depends on data the platform does not yet
  collect for every improvement class.

## Appendix A - Requirement traceability

Every BR identifier from the source requirements maps to a capability and to the
service that provides it. Process owners are humans; the "agent" column names the
executor bound to the process.

### Governance requirements (all fourteen processes)

| ID | Requirement | Where it lives | Status |
|---|---|---|---|
| BR-GOV-01 | Named human process owner; agents are executors only | `serv8-agent`, `agent.processes` + `agent.process_owners` + `agent.agent_bindings`; invariant 1 and 2 | Covered |
| BR-GOV-02 | Immutable audit of every agent decision (prompt, context, confidence, tool calls, output) | Platform `sentin8-ai` run and tool-call records plus each service's `audit_journal`; serv8 adds `agent.gate_decisions`; invariant 7 | Covered, except the confidence field (see gap G1) |
| BR-GOV-03 | Hard-stop approval gates on confidence below 80 percent, spend thresholds, high-risk production actions | `serv8-agent` `risk_classes` + binding thresholds; gate enforced in each domain service; `sentin8-ai` approvals + `sentin8-flow` tasks; a parked gate is offered to a candidate group, claimed, then decided (a candidate relation, a claim, an optional bounded delegation, then a decision); invariants 4 and 6 | Covered, except the spend threshold field (see gap G3) |
| BR-GOV-04 | API-first system of record for tickets, assets, service definitions, SLAs; REST plus MCP | Every service exposes `/v1` with Shield gates; `serv8-mcp` provides the MCP surface; RLS on every tenant table | Covered |
| BR-GOV-05 | Shadow mode for every new agent workflow before autonomous write access | `agent.agent_bindings` autonomy ladder; shadow holds read scopes only; invariant 3 and 11 | Covered, except the autonomy state on the platform agent record (see gap G2) |

### Process requirements

| ID | Requirement | Owner process | Agent (executor) | Service |
|---|---|---|---|---|
| BR-SPM-01 | Machine-readable service catalogue with live, pipeline, retired states, owners, eligibility, request workflows | SPM | none (human-maintained) | `serv8-catalog` |
| BR-SPM-02 | Portfolio agent recommends retiring underused services or creating new items | SPM | Portfolio Agent | `serv8-catalog`, `serv8-ops` |
| BR-SLM-01 | Structured SLAs and OLAs mapped to catalogue items | SLM | none | `serv8-catalog` - commitment (`service_levels`) separated from target (`service_targets`: metric x request type x priority) |
| BR-SLM-02 | SLA Monitor agent computes real-time breach probability and triggers pre-breach escalation | SLM | SLA Monitor Agent | `serv8-ops` (per-commitment probability, pending time excluded), `serv8-ticket` |
| BR-SRM-01 | Automatic aggregation of telemetry into scheduled standard reports | SRM | none (scheduled job) | `serv8-ops` |
| BR-SRM-02 | Reporting agent produces plain-language executive summaries | SRM | Reporting Agent | `serv8-ops` |
| BR-SACM-01 | Documented availability targets, RTO, and RPO per critical service | SACM | none | `serv8-ops` |
| BR-SACM-02 | Availability agent detects outages, triggers runbooks, schedules and verifies restore tests | SACM | Availability Agent | `serv8-ops` |
| BR-CAPM-01 | Infrastructure, storage, and licence utilisation tracked against thresholds | CAPM | none (ingest) | `serv8-ops` |
| BR-CAPM-02 | Capacity agent forecasts exhaustion and drafts procurement or scaling requests | CAPM | Capacity Agent | `serv8-ops` |
| BR-CRM-01 | Registry of customer groups, contacts, and communication preferences | CRM | none | `serv8-supplier` |
| BR-CRM-02 | Feedback agent analyses post-ticket sentiment and flags dissatisfaction | CRM | Feedback Agent | `serv8-supplier` |
| BR-SUPP-01 | Supplier registry linking vendors, underpinning contracts, and support channels to services | SUPP | none | `serv8-supplier` |
| BR-SUPP-02 | Supplier agent opens and tracks vendor tickets when a third party causes an incident | SUPP | Supplier Agent | `serv8-supplier` |
| BR-ISRM-01 | Omnichannel triage agent classifies incidents versus requests, assigns priority, logs the ticket | ISRM | Triage Agent | `serv8-ticket` (channel enum + a `requester_addresses` identity register) |
| BR-ISRM-02 | Resolver agents execute standard requests against identity and cloud providers | ISRM | Resolver Agent | `serv8-ticket` |
| BR-ISRM-03 | Major incident detection, war-room creation, and drafted status updates for human approval | ISRM | Major Incident Agent | `serv8-ticket` |
| BR-PM-01 | Problem detection agent clusters incidents by similarity to find recurring root causes | PM | Problem Detection Agent | `serv8-problem` |
| BR-PM-02 | Known error database queried automatically by triage to apply known workarounds | PM | Problem Detection Agent (writes), Triage Agent (reads) | `serv8-problem`, `serv8-ticket` |
| BR-CONFM-01 | Live CMDB of configuration items and their upstream and downstream dependencies | CONFM | none | `serv8-cmdb` - typed edges with `from_end`/`to_end` and path flags `is_complete`/`is_split` |
| BR-CONFM-02 | Discovery agent syncs cloud and SaaS inventory and flags unauthorised or drifted assets | CONFM | Discovery Agent | `serv8-cmdb` |
| BR-CHM-01 | Changes classified as standard, normal, or emergency | CHM | none | `serv8-change` |
| BR-CHM-02 | Change risk agent computes blast radius, auto-approves low-risk standard changes, and routes normal changes to a human CAB with a risk brief | CHM | Change Risk Agent | `serv8-change`, `serv8-cmdb` |
| BR-REL-01 | CI/CD integrated with ticketing so every deployment links to an approved change | REL | none (gate) | `serv8-change` |
| BR-REL-02 | Release agent verifies post-deploy health checks and triggers rollback or an incident on failure | REL | Release Agent | `serv8-change` |
| BR-ISM-01 | RBAC with least-privilege service accounts for every agent | ISM | none (platform identity) | `serv8-agent`, platform `sentin8-ai` |
| BR-ISM-02 | Security triage agent isolates endpoints, revokes tokens, and escalates confirmed incidents | ISM | Security Triage Agent | `serv8-secops` |
| BR-CSI-01 | Central CSI register tracking opportunities, owners, and expected return | CSI | none | `serv8-csi` |
| BR-CSI-02 | Optimisation agent audits human-resolved tickets weekly and drafts runbooks or agent skills | CSI | Optimization Agent | `serv8-csi`, `serv8-ticket` |

### Platform gaps surfaced by this traceability

Four requirements resolve partly onto platform capabilities that do not yet
carry the needed field. They are platform stories in the root `backlog.md`, never
serv8 code, because serv8 must stay free of platform-database access.

| Gap | Requirement | What is missing | Story |
|---|---|---|---|
| G1 | BR-GOV-02, BR-GOV-03 | No confidence score is stored on the platform run or tool-call record, so the "below 80 percent" gate has no source | `AGENTCONF-1` |
| G2 | BR-GOV-05 | The platform agent record has no shadow state; only active and disabled exist | `AGENTAUTO-1` |
| G3 | BR-GOV-03 | No spend threshold on the platform agent policy, so the financial gate cannot be configured | `AGENTSPEND-1` |
| G4 | BR-GOV-04 | The MCP surface needs the platform's `service_actions` catalogue to admit a tool kind that carries an MCP tool schema; today the kinds are HTTP action, Flow workflow, Func module, and builtin | `AGENTMCP-1` |

Until G1 to G3 land, the serv8 side can still record its own gate decisions, but
the confidence gate cannot read a platform score and must fail closed, which
blocks gated execution and leaves agents at shadow and advise. That is the
correct fail-closed behaviour; it is also why the platform stories are priority
`P0` for this vertical to deliver its acceptance criteria.

## Appendix B - Design rationale

Each structural decision below departs from a naive model for a stated reason.
The justification is the requirement it satisfies, not the tool it was
compared against: these are domain requirements for IT service management, and
they hold whether or not any particular product implements them.

| Decision | Requirement it satisfies | Why the business cares |
|---|---|---|
| A commitment is separated from its targets | A contract must be able to promise different numbers at different priorities, so the time value cannot live on the contract | A contract can promise 1 hour to acknowledge and 4 hours to resolve at high priority, and different numbers at low priority, from one commercial agreement |
| A ticket carries three commitments | Acknowledgement, keeping the customer informed, and fixing are three distinct promises | The organisation is measured fairly on "did we acknowledge in time", "did we keep replying", and "did we fix in time", separately |
| The SLA clock pauses on customer-pending | Time the customer holds the ticket is not time the team controls | A team is not reported as breaching an SLA for time the customer spent not replying |
| Escalation levels are criteria plus actions, not a threshold | Real escalation policy fires on conditions and does something consequential | Escalation can reassign, add an observer, notify, and remind, following the contract's actual rule rather than only elapsed percentage |
| The escalation instant is due plus pending shift plus level offset | The two instants must be derived through the same calendar, in a fixed order | An escalation never lands before the due date, and never ignores customer wait |
| Calendars are shared objects with holidays | Working time is a property of the organisation, not of each contract | Deadline arithmetic is correct on weekends, public holidays, and split shifts, and one calendar change fixes every contract using it |
| Ticket deadlines are denormalised and single-writer | The "what is about to breach" view must be fast and consistent | The breach report is an index scan rather than a multi-table join, and one writer means one truth |
| A state can exempt a ticket from SLA | Some states are not work the team can progress | "On hold by agreement" or "waiting on a third party" does not count as a breach |
| Reopening resets the baseline | A reopened ticket is new work, not a continuation of a missed deadline | A reopened ticket is not permanently breached, so the metric stays meaningful |
| Escalation is a visible state | Operators must see escalation in the queue, not infer it from notifications | An escalated ticket is filterable and obvious, so triage prioritises it |
| A security case has a state and a separate verdict | "Where is it" and "what was it" are different questions | The false-positive rate per detection is measurable, which is what tunes detection quality |
| Dependency paths report completeness and split | A blast radius must say whether it is bounded, holed, or fanning out | A CAB weighs three different risks differently, so the answer must distinguish them |
| A parked approval is offered, claimed, delegated, then decided | An unavailable owner must not stall a process, and two people must not both decide | Continuity of the approval path, with a bounded hand-off and no double decision |
| The MCP surface is off by default, host-allowlisted, same-origin, credential-class limited | A broad machine interface is an attack surface before it is a feature | The capability is opt-in, cannot be driven by a hostile page or a rebound hostname, and cannot be reached with the wrong credential type |
| Drafting an outbound reply is a different tool from sending it | Composing text is safe to automate; sending it is not | "Draft a customer reply" can be automated while "send it" stays gated |
| A form is constrained while it is filled, not only on submit | An agent composing a tool call is in the same position as a human filling a form | One rule set constrains both, so validation is not bypassed by a non-UI caller |
| A person has many addresses and the ticket records which was used | Identity is the person, not the address | The same customer writing from a second address is recognised, not treated as a stranger |
| The environment is the sole tenant key | One organisation operates several environments | Records, configuration, and agent authority never cross between environments by accident |
