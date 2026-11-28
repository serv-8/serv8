#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-License-Identifier: Apache-2.0
"""Emit a serv8 service's scaffolding from a specification.

The domain logic, the schema and the handlers are written by hand per service;
this emits the modules whose shape is identical across the vertical (store
context setting, server wiring, OpenAPI assembly, registration, lib). Running it
keeps those five files consistent instead of drifting per service.

Usage: python3 scripts/gen.py <leaf>
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


SPEC = {
    "cmdb": dict(
        name="CMDB",
        title="Serv8:CMDB",
        desc="Configuration items, typed dependency edges, bounded traversal "
             "that reports truncation, completeness and breakout separately, "
             "and discovery reconciliation that produces findings rather than "
             "silent record changes.",
        scopes=["serv8:cmdb:ci:read", "serv8:cmdb:ci:write", "serv8:cmdb:ci:retire",
                "serv8:cmdb:edge:write", "serv8:cmdb:drift:read", "serv8:cmdb:drift:decide",
                "serv8:cmdb:discovery:write"],
        internal=["serv8:cmdb:internal:traverse"],
        policy_entity="Serv8Cmdb",
        lib_doc="Configuration items and the graph they form. A dependency path\n"
                "//! reports three independent properties, because a bounded answer, an\n"
                "//! answer with a known hole, and an answer that under-counts fan-out are\n"
                "//! three different risks to weigh (`DESIGN.md` section 2).",
    ),
    "change": dict(
        name="Change",
        title="Serv8:Change",
        desc="Change classification, the one narrow conjunction that permits "
             "automatic approval, the stored blast radius stamped against a CMDB "
             "revision, and deployments that cannot exist without an approved "
             "change.",
        scopes=["serv8:change:change:read", "serv8:change:change:create",
                "serv8:change:change:write", "serv8:change:change:assess",
                "serv8:change:release:write", "serv8:change:deployment:create",
                "serv8:change:deployment:verify"],
        internal=["serv8:change:internal:execute"],
        policy_entity="Serv8Change",
        lib_doc="Change and release. The auto-approval predicate is a conjunction in\n"
                "//! one place, and a deployment without an approved change is refused\n"
                "//! (`DESIGN.md` section 8).",
    ),
    "problem": dict(
        name="Problem",
        title="Serv8:Problem",
        desc="Recurrence clustering over closed incidents, problems that only "
             "exist through a recorded promotion decision, and a known error "
             "database whose published workarounds triage may apply.",
        scopes=["serv8:problem:problem:read", "serv8:problem:problem:write",
                "serv8:problem:problem:confirm", "serv8:problem:problem:resolve",
                "serv8:problem:kedb:read", "serv8:problem:kedb:write",
                "serv8:problem:kedb:publish", "serv8:problem:cluster:read",
                "serv8:problem:cluster:promote"],
        internal=["serv8:problem:kedb:lookup"],
        policy_entity="Serv8Problem",
        lib_doc="Recurring incidents and the workarounds that end them. A cluster is a\n"
                "//! working set, a problem is a decision about one, and a known error is\n"
                "//! a published workaround - three distinct things (`DESIGN.md` section 2).",
    ),
    "ops": dict(
        name="Ops",
        title="Serv8:Ops",
        desc="Availability and continuity, capacity thresholds and forecasts, the "
             "per-commitment breach watch whose elapsed time excludes "
             "customer-held minutes, and reports whose numbers are computed by "
             "code.",
        scopes=["serv8:ops:availability:read", "serv8:ops:availability:write",
                "serv8:ops:availability:test", "serv8:ops:capacity:read",
                "serv8:ops:capacity:write", "serv8:ops:sla:read",
                "serv8:ops:report:read", "serv8:ops:report:write",
                "serv8:ops:signal:write"],
        internal=["serv8:ops:internal:scan"],
        policy_entity="Serv8Ops",
        lib_doc="Availability, capacity, the breach watch and reporting. Two properties\n"
                "//! are load-bearing: breach risk is scored per commitment, and a\n"
                "//! report's numbers are computed by code (`DESIGN.md` section 2 and 8).",
    ),
    "secops": dict(
        name="SecOps",
        title="Serv8:SecOps",
        desc="Security cases that separate where the case is from what it turned "
             "out to be, work items, and containment actions that never execute "
             "without a recorded approval.",
        scopes=["serv8:secops:signal:write", "serv8:secops:incident:read",
                "serv8:secops:incident:create", "serv8:secops:incident:confirm",
                "serv8:secops:containment:propose", "serv8:secops:revocation:read",
                "serv8:secops:task:write"],
        internal=["serv8:secops:internal:execute"],
        policy_entity="Serv8SecOps",
        lib_doc="A security case answers two different questions and this service keeps\n"
                "//! them apart: where the case is, and what it turned out to be\n"
                "//! (`DESIGN.md` section 3).",
    ),
    "supplier": dict(
        name="Supplier",
        title="Serv8:Supplier",
        desc="Suppliers and the contracts that bind them to a service, the vendor "
             "ticket that tracks a third-party dependency, the customer register, "
             "and post-ticket feedback.",
        scopes=["serv8:supplier:vendor:read", "serv8:supplier:vendor:write",
                "serv8:supplier:contract:write", "serv8:supplier:vendor_ticket:read",
                "serv8:supplier:vendor_ticket:write", "serv8:supplier:customer:read",
                "serv8:supplier:customer:write", "serv8:supplier:feedback:read",
                "serv8:supplier:feedback:write"],
        internal=[],
        policy_entity="Serv8Supplier",
        lib_doc="Suppliers, contracts, the vendor ticket bridge, customers and feedback.\n"
                "//! A supplier credential is a reference and a communication preference\n"
                "//! needs a lawful basis (`DESIGN.md` section 8).",
    ),
    "csi": dict(
        name="CSI",
        title="Serv8:CSI",
        desc="The improvement register that refuses orphan ideas, and the weekly "
             "optimisation scan that produces findings rather than silent "
             "automation.",
        scopes=["serv8:csi:improvement:read", "serv8:csi:improvement:write",
                "serv8:csi:finding:read", "serv8:csi:finding:promote",
                "serv8:csi:finding:draft"],
        internal=["serv8:csi:internal:scan"],
        policy_entity="Serv8Csi",
        lib_doc="Continual improvement. The register guard and the draft-is-not-active\n"
                "//! rule are stated business invariants, so they live in code\n"
                "//! (`DESIGN.md` section 5 and 8).",
    ),
    "mcp": dict(
        name="MCP",
        title="Serv8:MCP",
        desc="The stateless Model Context Protocol surface: a declared tool "
             "registry, JSON-Schema argument validation, caller-bearer "
             "passthrough, and the owning service as the authorization and audit "
             "authority.",
        scopes=["serv8:mcp:tool:read", "serv8:mcp:tool:call"],
        internal=[],
        policy_entity="Serv8Mcp",
        lib_doc="The stateless adapter. It holds no tables, no cache of domain facts and\n"
                "//! no authorization state, which is a constraint rather than an\n"
                "//! omission (`DESIGN.md` section 3).",
    ),
}


def store_rs(leaf, name):
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{name}
// SPDX-License-Identifier: Apache-2.0

//! Storage for Serv8:{name}.
//!
//! Every tenant query carries an explicit `env_id` predicate alongside
//! row-level security, and the tenant context is set on the same connection the
//! query uses.
//!
//! See `DESIGN.md` section 3.

use sqlx::PgConnection;
use uuid::Uuid;

/// Set the row-level-security tenant context and the caller identity.
///
/// The helper is transaction-local, so it MUST run on the connection the query
/// uses. A caller that continues after a failure sees an empty result set, so
/// the error must not be swallowed.
///
/// # Errors
///
/// Propagates a database failure.
pub async fn set_tenant_context(
    conn: &mut PgConnection,
    env_id: Uuid,
    auth: &sentin8::auth::client::AuthContext,
) -> Result<(), sqlx::Error> {{
    sqlx::query(
        "SELECT sentin8_set_tenant_context($1, $2, $3, $4, $5, false, $6, $7, '{leaf}')",
    )
    .bind(env_id)
    .bind(&auth.claims.sub)
    .bind(&auth.claims.token_tp)
    .bind(&auth.claims.scope)
    .bind(auth.is_platform_admin())
    .bind(auth.claims.is_env_admin())
    .bind(auth.claims.sentin8_auth_user_uuid())
    .execute(conn)
    .await
    .map(|_| ())
}}
'''


def server_rs(leaf, name, routes):
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{name}
// SPDX-License-Identifier: Apache-2.0

//! Axum state construction and the router.
//!
//! The shell owns the pool, the TLS posture, the middleware stack, the outbox
//! relay and the audit pusher. This module adds the Shield engine and the
//! workload registry the certificate path needs.
//!
//! See `DESIGN.md` section 2.

// Every router method the generated files may use; a service that does not
// need one would otherwise carry an unused-import warning.
#[allow(unused_imports)]
use axum::routing::{{delete, get, patch, post, put}};

use crate::handlers::{{self, AppState}};

/// Build the service state inside the shell's `with_state` closure.
///
/// # Errors
///
/// A failure here is fatal on purpose: a service that started without a Shield
/// engine would answer every read with a verdict it could not justify.
pub async fn build_state(core: sentin8::shell::ServiceCore) -> anyhow::Result<AppState> {{
    let workload_registry =
        match sentin8::auth::workload_registry::WorkloadMap::boot_load("serv8:{leaf}").await {{
            Ok(map) => map,
            Err(e) => {{
                tracing::warn!(
                    error = %e,
                    "serv8-{leaf}: workload registry unavailable at boot - \\
                     certificate-workload calls fail closed until the next boot"
                );
                sentin8::auth::workload_registry::WorkloadMap::boot_load_empty("serv8:{leaf}")
            }}
        }};

    Ok(AppState {{
        pool: core.pool.clone(),
        shell_config: core.config.clone(),
        workload_registry,
        policy: core.admin.policy.clone(),
        admin: core.admin.clone(),
    }})
}}

/// Add this service's routes onto the shell-provided router.
pub fn routes(router: axum::Router<AppState>) -> axum::Router<AppState> {{
    use sentin8::shield::admin as adm;

    router
        .route("/v1/health", get(handlers::health)){routes}
        .route(
            "/v1/admin/policy-sets",
            get(adm::list_policy_sets::<AppState>),
        )
        .route(
            "/v1/admin/policy-sets/{{name}}",
            get(adm::get_policy_set::<AppState>)
                .put(adm::put_policy_set::<AppState>)
                .delete(adm::delete_policy_set::<AppState>),
        )
        .route(
            "/v1/admin/policy-sets/{{name}}/test",
            post(adm::test_policy_set::<AppState>),
        )
        .route(
            "/v1/admin/policy-sets/enforce",
            post(adm::admin_enforce_policy_set::<AppState>),
        )
        .route(
            "/v1/admin/policy-sets/shadow",
            post(adm::admin_shadow_policy_set::<AppState>),
        )
        .route(
            "/v1/admin/policy-sets/disable",
            post(adm::admin_disable_policy_set::<AppState>),
        )
        .route(
            "/v1/admin/relations",
            get(adm::list_relations::<AppState>)
                .put(adm::put_relation::<AppState>)
                .delete(adm::delete_relation::<AppState>),
        )
        .route(
            "/v1/admin/relations/check",
            get(adm::check_relation::<AppState>),
        )
        .route(
            "/v1/admin/attributes",
            get(adm::list_attributes::<AppState>)
                .put(adm::put_attribute::<AppState>)
                .delete(adm::delete_attribute::<AppState>),
        )
}}
'''


def openapi_rs(spec, paths, schemas, tags):
    name = spec["name"]
    pl = "\n".join(f"        crate::handlers::{p}," for p in paths)
    sl = "\n".join(f"        crate::handlers::{s}," for s in schemas)
    tl = "\n".join(f'        (name = "{t[0]}", description = "{t[1]}"),' for t in tags)
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{name}
// SPDX-License-Identifier: Apache-2.0

//! OpenAPI document for Serv8:{name}.

use utoipa::OpenApi;

/// The assembled OpenAPI document.
#[derive(OpenApi)]
#[openapi(
    info(
        title = "{spec['title']}",
        description = "{spec['desc']}",
        license(name = "Apache-2.0")
    ),
    paths(
{pl}
    ),
    components(schemas(
{sl}
    )),
    tags(
{tl}
    )
)]
pub struct {name}OpenApi;

/// Serialize the OpenAPI document for the registration dump.
///
/// Returns `Value::Null` rather than panicking: this runs inside the CLI's
/// `--print-registration` path, where a panic would surface as an opaque
/// process crash instead of a diagnosable error.
pub fn dump() -> serde_json::Value {{
    use utoipa::OpenApi as _;
    serde_json::to_value({name}OpenApi::openapi()).unwrap_or(serde_json::Value::Null)
}}
'''


def registration_rs(leaf, spec, triggers):
    name = spec["name"]
    scopes = "\n".join(
        f'    AdminScope::Tuple("serv8:{leaf}:admin", "{s}"),' for s in spec["scopes"]
    )
    internal = "\n".join(
        f'    AdminScope::Tuple("serv8:{leaf}:service", "{s}"),' for s in spec["internal"]
    )
    trig = ""
    if triggers:
        entries = "\n".join(
            f'''            EventTriggerDecl {{
                event_type: "{t[0]}",
                target: serde_json::json!({{ "kind": "direct" }}),
                consumer_group: "{t[1]}",
                retry: serde_json::json!({{ "max_retries": 5, "backoff": "exponential" }}),
            }},'''
            for t in triggers
        )
        trig = f'''
use sentin8::registration::EventTriggerDecl;

/// The events this service consumes.
///
/// A reaction this service owns is a direct consumer of the stream, not a
/// function: the vertical routes work to the service that owns it.
fn event_triggers() -> &'static [EventTriggerDecl] {{
    use std::sync::OnceLock;
    static TRIGGERS: OnceLock<&'static [EventTriggerDecl]> = OnceLock::new();
    TRIGGERS.get_or_init(|| {{
        let decls = vec![
{entries}
        ];
        Box::leak(decls.into_boxed_slice())
    }})
}}
'''
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{name}
// SPDX-License-Identifier: Apache-2.0

//! Service self-registration data for Serv8:{name}.
//!
//! Output via `--print-registration`. `sentin8-cli vertical enroll` provisions
//! the platform and vertical rows from it.
//!
//! See `registry.md` and `DESIGN.md` section 4.

use sentin8::registration::{{
    AdminScope, M2mGrant, PgRole, PolicySetDecl, Registration, SqlMigration,
}};

const SQL_1_INIT: &str = include_str!("../sql/init.sql");

const PG_ROLES: &[PgRole] = &[PgRole {{
    scope: "serv8:{leaf}:read,serv8:{leaf}:write",
    role: "serv8_{leaf}_service",
    bypass_rls: false,
    database: "serv8",
    cross_schema_grants: &[],
}}];

const ADMIN_SCOPES: &[AdminScope] = &[
{scopes}
{internal}
];

const M2M_GRANTS: &[M2mGrant] = &[
    M2mGrant {{
        workload: "serv8:{leaf}",
        scopes: &["sentin8:bus:produce", "sentin8:bus:consume"],
    }},
    M2mGrant {{
        workload: "{leaf}",
        scopes: &["sentin8:bus:produce", "sentin8:bus:consume"],
    }},
    M2mGrant {{
        workload: "serv8:{leaf}-policy",
        scopes: &["sentin8:bus:consume", "sentin8:stat:measure"],
    }},
    M2mGrant {{
        workload: "{leaf}-policy",
        scopes: &["sentin8:bus:consume", "sentin8:stat:measure"],
    }},
    M2mGrant {{
        workload: "{leaf}-audit",
        scopes: &["sentin8:sys:audit:write"],
    }},
];

const POLICIES: &[PolicySetDecl] = &[PolicySetDecl {{
    policy_set_name: "serv8-{leaf}-authorization",
    description: "Read in the environment; write behind the administrative scope.",
    policies: r#"
permit(
    principal,
    action,
    resource
) when {{
    principal.env_id == resource.env_id
    && principal.has_scope("serv8:{leaf}:admin")
}};
"#,
    schema: None,
    mode: "enforced",
    default_enabled: true,
}}];
{trig}
/// Print the registration JSON for the CLI.
///
/// # Errors
///
/// Propagates a serialization failure rather than emitting a partial document.
pub fn print(section: Option<String>) -> anyhow::Result<()> {{
    let reg = Registration {{
        service_type: "serv8:{leaf}",
        subdomain: "{leaf}",
        health_path: "/v1/health",
        exposure: "internal",
        admin_scopes: ADMIN_SCOPES,
        error_codes: &[],
        consent_providers: &[],
        consent_flows: &[],
        admin_ui: None,
        sql_migrations: vec![SqlMigration {{
            version: 1,
            name: "init",
            sql: SQL_1_INIT,
        }}],
        pg_roles: PG_ROLES,
        policies: POLICIES,
        relations: &[],
        event_triggers: {"event_triggers()" if triggers else "&[]"},
        schedules: &[],
        audit_findings: None,
        service_actions: None,
        m2m_grants: Some(M2M_GRANTS),
        openapi_url: "/openapi.json",
        openapi: crate::openapi::dump,
    }};
    sentin8::registration::print_registration(section, &reg, crate::openapi::dump)
}}
'''


def lib_rs(leaf, spec):
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{spec["name"]}
// SPDX-License-Identifier: Apache-2.0

//! Sentin8 Serv8:{spec["name"]}.
//!
//! {spec["lib_doc"]}

#![deny(missing_docs)]

/// Request authentication - certificate first, bearer fallback.
pub mod auth;
/// Pure domain logic.
pub mod domain;
/// HTTP handlers.
pub mod handlers;
/// OpenAPI spec assembly.
pub mod openapi;
/// The Shield authorization bridge.
pub mod policy;
/// Service self-registration declarations.
pub mod registration;
/// Axum router and state construction.
pub mod server;
/// Storage: the SQL behind each handler.
pub mod store;
'''


def generate(leaf, routes, paths, schemas, tags, triggers=()):
    spec = SPEC[leaf]
    d = ROOT / f"serv8-{leaf}" / "src"
    d.mkdir(parents=True, exist_ok=True)
    (d / "store.rs").write_text(store_rs(leaf, spec["name"]))
    (d / "server.rs").write_text(server_rs(leaf, spec["name"], routes))
    (d / "openapi.rs").write_text(openapi_rs(spec, paths, schemas, tags))
    (d / "registration.rs").write_text(registration_rs(leaf, spec, triggers))
    (d / "lib.rs").write_text(lib_rs(leaf, spec))
    print(f"generated serv8-{leaf}: store, server, openapi, registration, lib")


if __name__ == "__main__":
    print("import and call generate()")
