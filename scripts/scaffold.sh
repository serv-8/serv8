#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-License-Identifier: Apache-2.0
#
# Emit the boilerplate every serv8 service repo shares: the manifest, the
# toolchain pin, the ignore rules, the Makefile, the legal pair, and the
# modules that are identical across services (auth, policy). The per-service
# parts (sql, domain, store, handlers, server, openapi, registration) are
# written by hand because they are the service.
#
# Usage: scripts/scaffold.sh <leaf> <Name>
#   leaf: catalog   Name: Catalog

set -euo pipefail

leaf="${1:?leaf}"
name="${2:?Name}"
description="${3:-the service}"
dir="$(cd "$(dirname "$0")/.." && pwd)"
svc="$dir/serv8-$leaf"
upper="$(echo "$leaf" | tr '[:lower:]' '[:upper:]')"

mkdir -p "$svc/src" "$svc/sql" "$svc/.github"

# --- Cargo.toml -----------------------------------------------------------
cat > "$svc/Cargo.toml" <<TOML
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-FileCopyrightText: Copyright Contributors to the Serv8:$name
# SPDX-License-Identifier: Apache-2.0

[package]
name = "serv8-$leaf"
version = "1.0.0"
edition = "2021"
license = "MIT OR Apache-2.0"
repository = "https://github.com/Serv8-dev/serv8-$leaf"
rust-version = "1.85"
description = "Serv8:$name - $description"

[[bin]]
name = "serv8-$leaf"
path = "src/main.rs"

[lib]
name = "serv8_${leaf}_server"
path = "src/lib.rs"

[dependencies]
# THE SDK pin: the only platform dependency, carrying the shared library
# workspace (config, shell, shield, bus, audit, registration) behind the
# \`sentin8\` facade.
sentin8 = { git = "https://github.com/Sentin8/sentin8-sdk", tag = "sdk-v1.0.0" }
# The vertical namespace facade: every serv8 wire contract.
serv8 = { git = "https://github.com/Serv8-dev/serv8-sdk", tag = "serv8-v1.0.0" }

axum = { version = "0.8", features = ["macros"] }
tokio = { version = "1", features = ["full"] }
tower = { version = "0.5", features = ["util"] }
tower-http = { version = "0.7", features = ["trace", "cors", "compression-gzip", "limit"] }
hyper = { version = "1", features = ["full"] }
serde = { version = "1", features = ["derive"] }
serde_json = "1"
tracing = "0.1"
tracing-subscriber = { version = "0.3", features = ["env-filter", "json"] }
sqlx = { version = "0.8", features = ["runtime-tokio", "tls-native-tls", "postgres", "uuid", "chrono", "json", "macros"] }
dotenvy = "0.15"
uuid = { version = "1", features = ["v4", "v5", "serde"] }
chrono = { version = "0.4", features = ["serde"] }
thiserror = "1"
anyhow = "1"
utoipa = { version = "5", features = ["chrono", "uuid"] }
reqwest = { version = "0.12", features = ["json", "rustls-tls-native-roots-no-provider"], default-features = false }

[dev-dependencies]
tokio-test = "0.4"

# Dev-tree override: resolve the platform SDK from the sibling checkout so
# cross-crate changes are testable before a tag.
[patch."https://github.com/Sentin8/sentin8-sdk"]
sentin8 = { path = "../../sentin8/sentin8-sdk/facade" }
sentin8-middleware = { path = "../../sentin8/sentin8-sdk/core/middleware" }
sentin8-config = { path = "../../sentin8/sentin8-sdk/core/config" }
sentin8-registration = { path = "../../sentin8/sentin8-sdk/core/registration" }
sentin8-m2m = { path = "../../sentin8/sentin8-sdk/identity/m2m" }
sentin8-workload-registry = { path = "../../sentin8/sentin8-sdk/identity/workload-registry" }
sentin8-tls = { path = "../../sentin8/sentin8-sdk/tls/tls" }
sentin8-tls-contracts = { path = "../../sentin8/sentin8-sdk/tls/contracts" }
sentin8-auth-client = { path = "../../sentin8/sentin8-sdk/identity/auth-client" }
sentin8-shield = { path = "../../sentin8/sentin8-sdk/shield/shield" }
sentin8-bus-client = { path = "../../sentin8/sentin8-sdk/bus/client" }
sentin8-bus-contracts = { path = "../../sentin8/sentin8-sdk/bus/contracts" }
sentin8-outbox = { path = "../../sentin8/sentin8-sdk/bus/outbox" }
sentin8-audit = { path = "../../sentin8/sentin8-sdk/shell/audit" }
sentin8-shell = { path = "../../sentin8/sentin8-sdk/shell/shell" }
sentin8-errors = { path = "../../sentin8/sentin8-sdk/core/errors" }
sentin8-crypto = { path = "../../sentin8/sentin8-sdk/core/crypto" }
sentin8-build-info = { path = "../../sentin8/sentin8-sdk/core/build-info" }
sentin8-idempotency = { path = "../../sentin8/sentin8-sdk/core/idempotency" }
sentin8-membus = { path = "../../sentin8/sentin8-sdk/bus/membus" }
sentin8-openapi = { path = "../../sentin8/sentin8-sdk/core/openapi" }
sentin8-rfw = { path = "../../sentin8/sentin8-sdk/core/rfw" }
sentin8-service-discovery = { path = "../../sentin8/sentin8-sdk/core/service-discovery" }

[patch."https://github.com/Serv8-dev/serv8-sdk"]
serv8 = { path = "../serv8-sdk/facade" }
serv8-agent-contracts = { path = "../serv8-sdk/crates/agent/contracts" }
serv8-catalog-contracts = { path = "../serv8-sdk/crates/catalog/contracts" }
serv8-ticket-contracts = { path = "../serv8-sdk/crates/ticket/contracts" }
serv8-problem-contracts = { path = "../serv8-sdk/crates/problem/contracts" }
serv8-cmdb-contracts = { path = "../serv8-sdk/crates/cmdb/contracts" }
serv8-change-contracts = { path = "../serv8-sdk/crates/change/contracts" }
serv8-secops-contracts = { path = "../serv8-sdk/crates/secops/contracts" }
serv8-ops-contracts = { path = "../serv8-sdk/crates/ops/contracts" }
serv8-supplier-contracts = { path = "../serv8-sdk/crates/supplier/contracts" }
serv8-csi-contracts = { path = "../serv8-sdk/crates/csi/contracts" }
serv8-mcp-contracts = { path = "../serv8-sdk/crates/mcp/contracts" }
TOML

# --- toolchain ------------------------------------------------------------
cp "$dir/serv8-agent/rust-toolchain.toml" "$svc/rust-toolchain.toml"

# --- gitignore ------------------------------------------------------------
cat > "$svc/.gitignore" <<'IGN'
# Build artifacts
/target

# Local environment (never commit secrets/DSNs)
/.env

# Temporary files (AGENTS.md discipline)
/.tmp/

# sqlx offline cache is COMMITTED (.sqlx/) - consumer builds run offline.
# Cargo.lock is COMMITTED - reproducible pins for a binary/service repo.

# Editor / OS noise
.DS_Store
*.swp
.idea/
.vscode/
/.github/
IGN

# --- legal pair -----------------------------------------------------------
cp "$dir/LICENSE" "$svc/LICENSE"
cp "$dir/SECURITY.md" "$svc/SECURITY.md"
sed -e "s/serv8 vertical group/serv8 $leaf service/" "$dir/NOTICE" > "$svc/NOTICE"

# --- Makefile -------------------------------------------------------------
sed -e "s/serv8-agent/serv8-$leaf/" "$dir/serv8-agent/Makefile" > "$svc/Makefile"

# --- main.rs --------------------------------------------------------------
cat > "$svc/src/main.rs" <<RS
// SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
// SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
// SPDX-FileCopyrightText: Copyright Contributors to the Serv8:$name
// SPDX-License-Identifier: Apache-2.0

//! Sentin8 Serv8:$name.
//!
//! Boot runs on the platform \`sentin8-shell\` crate: the registration flag, the
//! PQ provider, config, the capped pool, the state binding, the OpenAPI merge,
//! the middleware stack and the PQ-TLS listener are shell-owned, as are the
//! outbox relay and the audit-journal pusher. This binary supplies only the
//! registration data, the state and the routes.
//!
//! See \`DESIGN.md\`.

use serv8_${leaf}_server::{openapi, registration, server};
use utoipa::OpenApi;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    sentin8::shell::serve(
        sentin8::shell::Sentin8Shell::new("serv8:$leaf", "SERV8_$upper")
            .with_registration(registration::print)
            .with_state(server::build_state)
            .with_own_health()
            .with_router(|router, _state| server::routes(router))
            .with_openapi(openapi::${name}OpenApi::openapi()),
    )
    .await
}
RS

# --- auth.rs (identical across services) ----------------------------------
sed -e "s/Serv8:Agent/Serv8:$name/g" -e "s/serv8-agent/serv8-$leaf/g" \
    -e "s/\"serv8:agent\"/\"serv8:$leaf\"/g" \
    "$dir/serv8-agent/src/auth.rs" > "$svc/src/auth.rs"

# --- policy.rs (identical across services) --------------------------------
sed -e "s/Serv8:Agent/Serv8:$name/g" \
    "$dir/serv8-agent/src/policy.rs" > "$svc/src/policy.rs"

echo "scaffolded $svc"
