#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-License-Identifier: Apache-2.0
#
# Validate a service's migration against the live dev PostgreSQL without
# touching the real serv8 database: create a scratch database, install the
# platform tenant-context predicates, apply the service's DDL, and report any
# failure. The scratch database is dropped on success.
#
# Usage: scripts/sqlcheck.sh <leaf>

set -euo pipefail

leaf="${1:?leaf}"
root="$(cd "$(dirname "$0")/.." && pwd)"
tree="$(cd "$root/.." && pwd)"
db="serv8_check_${leaf}"
sql="$root/serv8-${leaf}/sql/init.sql"
role="serv8_${leaf}_service"

[ -f "$sql" ] || { echo "no migration at $sql"; exit 1; }
mkdir -p "$tree/.tmp"

pg() { docker exec -i sentin8-postgres psql -U sentin8 "$@"; }

pg -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
pg -d postgres -q -c "CREATE DATABASE $db"

# Roles are cluster-wide, so the GRANT block needs one to exist.
if ! pg -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='$role'" | grep -q 1; then
    pg -d postgres -q -c "CREATE ROLE $role NOLOGIN"
fi

# Reproduce only the RLS predicates the policies call. The rest of the platform
# helper set depends on platform tables this database does not have, so it is
# deliberately not copied.
: > "$tree/.tmp/pg-helpers.sql"
for fn in sentin8_context_initialized sentin8_current_env_id sentin8_is_env_admin \
          sentin8_current_org_id sentin8_current_sentin8_auth_user_id \
          sentin8_has_scope sentin8_bypass_rls sentin8_current_subject_id \
          sentin8_current_token_tp; do
    # `pg_get_functiondef` emits the body without its terminating semicolon, so
    # the file would be one unterminated statement without this append.
    pg -d sentin8 -tAc "SELECT pg_get_functiondef(p.oid) || ';'
       FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
       WHERE n.nspname = 'public' AND p.proname = '$fn'" >> "$tree/.tmp/pg-helpers.sql"
done

docker cp "$tree/.tmp/pg-helpers.sql" sentin8-postgres:/tmp/pg-helpers.sql >/dev/null
pg -d "$db" -q -f /tmp/pg-helpers.sql >/dev/null 2>&1 || true

# Prove the predicate landed before blaming the migration.
if ! pg -d "$db" -tAc "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname='public' AND p.proname='sentin8_context_initialized'" | grep -q 1; then
    echo "FAIL $leaf: could not install the RLS predicate, see $tree/.tmp/pg-helpers.sql"
    exit 1
fi

docker cp "$sql" sentin8-postgres:/tmp/svc-$leaf.sql >/dev/null
if pg -d "$db" -q -v ON_ERROR_STOP=1 -f /tmp/svc-$leaf.sql > "$tree/.tmp/sqlcheck-$leaf.log" 2>&1; then
    echo "OK  $leaf migration applies"
    pg -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
else
    echo "FAIL $leaf"
    grep -i "error" "$tree/.tmp/sqlcheck-$leaf.log" | head -10
    pg -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
    exit 1
fi
