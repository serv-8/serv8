#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-License-Identifier: Apache-2.0
"""Emit the serv8 service modules that are identical in shape.

Auth and policy are already scaffolded. This generates store.rs, server.rs,
openapi.rs, registration.rs and lib.rs from a per-service specification, so the
hand-written files are only the schema and the domain logic.
"""

import sys
from pathlib import Path


def store_rs(leaf, name, table_prefix):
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
/// uses.
///
/// # Errors
///
/// Propagates a database failure; a caller that continues after one sees an
/// empty result set.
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

/// Read a row by id from a table in this service's schema.
///
/// A small helper rather than a generic layer: the vertical has no cross-schema
/// read, so every read names its own table and its own `env_id` predicate.
///
/// # Errors
///
/// Propagates a database failure.
pub async fn exists(
    conn: &mut PgConnection,
    env_id: Uuid,
    table: &str,
    id: Uuid,
) -> Result<bool, sqlx::Error> {{
    // The table name is supplied only by this crate's own literals, never by a
    // caller: `query_scalar` cannot parameterise an identifier, and a dynamic
    // table name from a request would be an injection surface.
    let sql = format!("SELECT EXISTS (SELECT 1 FROM {table_prefix}.{{table}} WHERE env_id = $1 AND id = $2)");
    sqlx::query_scalar::<_, bool>(&sql)
        .bind(env_id)
        .bind(id)
        .fetch_one(&mut *conn)
        .await
}}


'''


def server_rs(leaf, name, routes, app_state_extra="", state_fields="", state_build=""):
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

use axum::routing::{{get, patch, post, put}};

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
                    "serv8-{leaf}: workload registry unavailable at boot - certificate-workload \\
                     calls fail closed until the next boot"
                );
                sentin8::auth::workload_registry::WorkloadMap::boot_load_empty("serv8:{leaf}")
            }}
        }};
{state_build}
    Ok(AppState {{
        pool: core.pool.clone(),
        shell_config: core.config.clone(),
        workload_registry,
        policy: core.admin.policy.clone(),
        admin: core.admin.clone(),{state_fields}
    }})
}}

/// Add this service's routes onto the shell-provided router.
pub fn routes(router: axum::Router<AppState>) -> axum::Router<AppState> {{
    use sentin8::shield::admin as adm;

    router
        .route("/v1/health", get(handlers::health)){routes}
        // Sentin8:Policy admin API (shared implementation).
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


def openapi_rs(leaf, name, title, desc, paths, schemas, tags):
    path_lines = "\n".join(f"        crate::handlers::{p}," for p in paths)
    schema_lines = "\n".join(f"        crate::handlers::{s}," for s in schemas)
    tag_lines = "\n".join(f'        (name = "{t[0]}", description = "{t[1]}"),' for t in tags)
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
        title = "{title}",
        description = "{desc}",
        license(name = "Apache-2.0")
    ),
    paths(
{path_lines}
    ),
    components(schemas(
{schema_lines}
    )),
    tags(
{tag_lines}
    )
)]
pub struct {name}OpenApi;

/// Serialize the OpenAPI document for the registration dump.
///
/// Returns `Value::Null` rather than panicking: this runs inside the CLI's
/// `--print-registration` path, where a panic would surface as an opaque process
/// crash instead of a diagnosable error.
pub fn dump() -> serde_json::Value {{
    use utoipa::OpenApi as _;
    serde_json::to_value({name}OpenApi::openapi()).unwrap_or(serde_json::Value::Null)
}}
'''


def lib_rs(leaf, name, extra_docs):
    return f'''// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:{name}
// SPDX-License-Identifier: Apache-2.0

//! Sentin8 Serv8:{name}.
//!
{extra_docs}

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


def write(path, content):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(content)
    print(f"wrote {path}")


if __name__ == "__main__":
    print("library only; import from another script")
