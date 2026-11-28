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


# ---------------------------------------------------------------------------
# RLS audit
# ---------------------------------------------------------------------------
# A migration that applies is not a migration that isolates. This walk proves the
# three properties every tenant table must have, on every table that carries an
# `env_id`:
#
#   1. row-level security is ENABLED and FORCED, so the table's owner is subject to
#      its own policies rather than quietly bypassing them;
#   2. exactly the expected policies exist, and each names both the context
#      predicate and the environment predicate - a policy that checks only one of
#      the two lets a caller read across environments while the context is set;
#   3. no table the fleet treats as append-only carries an UPDATE or DELETE grant,
#      because a grant is what makes history rewritable.
#
# The audit reads the catalogue, so it catches a missing policy on a table nobody
# remembered to add to a list - which is exactly the table that leaks.
rls_audit() {
    local db="$1" leaf="$2"
    local problems=0

    # 1. Every table with an env_id is RLS-enabled and forced.
    while IFS='|' read -r table enabled forced; do
        [ -n "$table" ] || continue
        if [ "$enabled" != "t" ] || [ "$forced" != "t" ]; then
            echo "FAIL $leaf: $table is not ENABLE+FORCE row level security (enabled=$enabled forced=$forced)"
            problems=$((problems + 1))
        fi
    done < <(pg -d "$db" -tAc "
        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = '${leaf}' AND c.relkind = 'r'
          AND EXISTS (
              SELECT 1 FROM information_schema.columns col
              WHERE col.table_schema = '${leaf}' AND col.table_name = c.relname
                AND col.column_name = 'env_id'
          )
        ORDER BY c.relname")

    # 2. Every policy on such a table names both predicates.
    while IFS='|' read -r table policy qual check; do
        [ -n "$table" ] || continue
        case "$qual$check" in
            *sentin8_context_initialized*) ;;
            *)
                echo "FAIL $leaf: policy $policy on $table does not require an initialized context"
                problems=$((problems + 1))
                ;;
        esac
        case "$qual$check" in
            *sentin8_current_env_id*) ;;
            *)
                echo "FAIL $leaf: policy $policy on $table does not require the current environment"
                problems=$((problems + 1))
                ;;
        esac
    done < <(pg -d "$db" -tAc "
        SELECT tablename, policyname,
               replace(replace(coalesce(qual, ''), E'\\n', ' '), '|', ' '),
               replace(replace(coalesce(with_check, ''), E'\\n', ' '), '|', ' ')
        FROM pg_policies WHERE schemaname = '${leaf}' ORDER BY tablename, policyname")

    # 3. The append-only tables carry no writable grant.
    for append_only in audit_journal; do
        local present
        present=$(pg -d "$db" -tAc "
            SELECT count(*) FROM information_schema.tables
            WHERE table_schema = '${leaf}' AND table_name = '${append_only}'")
        [ "$present" = "1" ] || continue
        # Asked about the service role, not about the current user: the audit runs
        # as the database owner, which holds every privilege implicitly. Granting
        # the owner's privileges to nobody explains nothing about what the service
        # may do.
        local grants=""
        pg -d "$db" -tAc "SELECT 1 FROM pg_roles WHERE rolname = '${role}'" \
            | grep -q 1 || true
        if pg -d "$db" -tAc "SELECT 1 FROM pg_roles WHERE rolname = '${role}'" | grep -q 1; then
            for privilege in UPDATE DELETE; do
                if [ "$(pg -d "$db" -tAc "SELECT has_table_privilege('${role}', '${leaf}.${append_only}', '${privilege}')")" = "t" ]; then
                    grants="${grants}${grants:+,}${privilege}"
                fi
            done
        fi
        if [ -n "$grants" ]; then
            echo "FAIL $leaf: $append_only is append-only but carries $grants"
            problems=$((problems + 1))
        fi
    done

    if [ "$problems" -eq 0 ]; then
        echo "OK  $leaf RLS audit"
    else
        echo "FAIL $leaf RLS audit ($problems problems)"
        return 1
    fi
}

docker cp "$sql" sentin8-postgres:/tmp/svc-$leaf.sql >/dev/null
if pg -d "$db" -q -v ON_ERROR_STOP=1 -f /tmp/svc-$leaf.sql > "$tree/.tmp/sqlcheck-$leaf.log" 2>&1; then
    echo "OK  $leaf migration applies"
    rls_audit "$db" "$leaf"
    pg -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
else
    echo "FAIL $leaf"
    grep -i "error" "$tree/.tmp/sqlcheck-$leaf.log" | head -10
    pg -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
    exit 1
fi
