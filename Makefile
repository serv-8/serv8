# SPDX-FileCopyrightText: Copyright Logically Magic Inc. <hello@logicallymagic.com>
# SPDX-FileCopyrightText: Copyright Hamid Jahanzad <Hamid@Jahanzad.com>
# SPDX-FileCopyrightText: Copyright Contributors to the Serv8
# SPDX-License-Identifier: Apache-2.0

# Makefile - serv8/ vertical group (the bank8/hotel8/wallet8 pattern).
#
# Group build in DAG order: the serv8-sdk facade first, then the services.
# There is NO docker-compose here: the platform group (../sentin8/) owns the
# dev infrastructure (PostgreSQL + Valkey), and this vertical's services
# consume it over their certificate identity. Each child service repo is an
# independent Cargo workspace, so this file is convenience, not necessity.
#
# Design references: serv8/DESIGN.md §1 (scope), registry.md (registration
# contract), sentin8-architecture-principles.md §2.1 (crate namespace).

SHELL := /bin/bash
CARGO ?= cargo
CLI ?= ../sentin8/target/release/sentin8-cli

# Fleet startup mirrors the bank8/hotel8 group pattern: the group's own env
# carries the per-service DSNs (`SERV8_*_DATABASE_URL`), the group Makefile
# sources BOTH the tree env and its own, and captain - which propagates each
# declared `database_env_vars` entry to the child it spawns - is started from
# THAT environment. Without the group env every service falls back to the
# platform `DATABASE_URL` and writes fail row-level security in the vertical
# database, because the rows it reads and writes live in `serv8`, not `sentin8`.
TREE_ROOT := $(abspath ..)
ROOT_ENV := $(TREE_ROOT)/.env
GROUP_ENV := $(CURDIR)/.env
CLI_DIR := $(TREE_ROOT)/sentin8/sentin8-cli
CLI_BIN := $(firstword $(wildcard $(CLI_DIR)/target/debug/sentin8-cli) $(wildcard $(CLI_DIR)/target/release/sentin8-cli))
CLI_RUN = $(if $(CLI_BIN),$(CLI_BIN),$(CLI))

# Separators BEFORE the variables that expand them: these are `:=` (immediate),
# so a SPACE defined further down would have expanded to nothing here and the
# comma-join below would have been a no-op.
COMMA := ,
SPACE := $(subst ,, )

# Canonical service types carry the vertical namespace. `SERVICE_TYPES` is the
# space-joined form (a make list, used by the stop filter); `GROUP_SCOPE` is the
# COMMA-joined form, because the captain's boot allow-list splits on commas
# ONLY (sentin8-captain config.rs: split(','), tokens edge-trimmed). Space-join
# that env var and the whole group becomes ONE bogus token that matches no
# catalog entry, so a scoped cold boot silently spawns nothing.
SERVICE_KINDS := agent catalog ticket problem cmdb change secops ops supplier csi mcp
SERVICE_TYPES := $(addprefix serv8:,$(SERVICE_KINDS))
GROUP_SCOPE := $(subst $(SPACE),$(COMMA),$(SERVICE_TYPES))

# Where the spawned captain looks for this group's binaries. The default
# resolution only covers `{root}/target/<profile>`, which holds no vertical
# service - every sibling group exports the `{repo}/target/<profile>` chain.
BINARY_DIR = $(if $(RELEASE),release,debug)
PREFIX_DIRS := $(wildcard $(TREE_ROOT)/sentin8/sentin8-*/target/$(BINARY_DIR)) $(abspath $(wildcard */target/$(BINARY_DIR)))
PREFIX := $(subst $(SPACE),:,$(strip $(PREFIX_DIRS:%=%)))

# The sqlx checked macros build against COMMITTED .sqlx offline caches (the
# platform Makefile build-one convention: builds never connect). Regenerate
# with `make sqlx-prepare` against the live dev database.
sqlx_env = set -a; [ -f ../.env ] && . ../.env; set +a; export SQLX_OFFLINE=true

SERVICES := $(SERVICE_KINDS)
SDK_DIR := serv8-sdk
APPS := desk portal admin board approvals

# Build identity stamps (sentin8-build-info README §3): the health payload's
# `version`/`build` fields come from these, so captain's VERSION column is
# populated. Omit them and every instance reports an empty version. The stamps
# ride the SAME shell line as the cargo command - make runs each recipe line in
# its own shell, so a standalone `export` would evaporate. `git rev-parse` runs
# AFTER the `cd` into the repo, so it resolves that repo's own HEAD.
stamp_env = SENTIN8_BUILD_PROFILE=$(if $(RELEASE),release,debug) SENTIN8_GIT_SHA=$$(git rev-parse --short HEAD 2>/dev/null)

.PHONY: help init enroll build build-sdk build-services build-apps test test-apps e2e test-e2e sqlx-prepare clean status start stop

help: ## Show this help
	@echo "serv8/ vertical group"
	@grep -E '^[a-z0-9-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

init: ## Create the serv8 database and apply every service's SQL
	$(CLI) vertical init $(SERVICES)

enroll: ## Register services, scopes, triggers and schedules with the platform
	$(CLI) vertical enroll $(SERVICES)

build: build-sdk build-services build-apps ## Build the group in DAG order (SDK, services, apps)

build-sdk: ## Build the serv8 namespace facade workspace
	cd $(SDK_DIR) && $(call stamp_env) $(CARGO) build --workspace --release

build-services: ## Build every service
	@set -e; for s in $(SERVICES); do \
		echo "== serv8-$$s"; \
		( cd serv8-$$s && $(call stamp_env) $(CARGO) build --workspace --release ); \
	done
test: ## Run every service's test suite
	@set -e; for s in $(SERVICES); do \
		echo "== serv8-$$s"; \
		( cd serv8-$$s && $(sqlx_env) && $(CARGO) test --workspace ); \
	done

build-apps: ## Build every Flutter web app (needs the shared sentin8-flutter SDK)
	@test -d ../sentin8/sentin8-flutter || { \
		echo "ERROR: ../sentin8/sentin8-flutter missing - clone the platform group" >&2; \
		exit 1; \
	}
	@set -e; for a in $(APPS); do \
		echo "== serv8-$$a"; \
		( cd serv8-$$a && flutter pub get && flutter build web --release ); \
	done

test-apps: ## Analyze and test every Flutter app
	@set -e; for a in $(APPS); do \
		echo "== serv8-$$a"; \
		( cd serv8-$$a && flutter analyze && flutter test ); \
	done

e2e: ## Run the end-to-end suite (needs a booted fleet + SENTIN8_DOMAIN)
	@test -d serv8-e2e || { \
		echo "ERROR: serv8-e2e missing - clone the vertical repo" >&2; exit 1; \
	}
	@cd serv8-e2e && $(MAKE) test

test-e2e: e2e ## Alias for e2e

sqlx-prepare: ## Regenerate the .sqlx offline caches against the live dev DB
	@set -e; for s in $(SERVICES); do \
		echo "== serv8-$$s"; \
		( cd serv8-$$s && $(sqlx_env) && unset SQLX_OFFLINE && $(CARGO) sqlx prepare --workspace ); \
	done

status: ## Show this vertical's services in the captain fleet
	$(CLI) captain status | grep -E "serv8-" || true

clean: ## Remove build output for every service and app
	@for s in $(SERVICES); do ( cd serv8-$$s && $(CARGO) clean ); done
	@for a in $(APPS); do ( cd serv8-$$a && flutter clean ) || true; done

# ── fleet lifecycle ─────────────────────────────────────────────────────
# `start` is idempotent: when the captain is already up the group joins via
# the API (`captain start <types>`), and when it is down the group boots its
# own scope. Either way the per-service DSNs are in the environment the CLI
# (and therefore the captain's child spawn) inherits.
start: ## Start this group's services (idempotent; captain up or cold)
	@export SENTIN8_CAPTAIN_BINARY_PREFIX="$(PREFIX)"; \
	set -a; [ -f $(ROOT_ENV) ] && . $(ROOT_ENV); [ -f $(GROUP_ENV) ] && . $(GROUP_ENV); set +a; \
	export SENTIN8_RUN_DIR="$(TREE_ROOT)/.run"; \
	export SENTIN8_LOG_DIR="$(TREE_ROOT)/.run/logs"; \
	export SENTIN8_CAPTAIN_SOCK="$(TREE_ROOT)/.run/captain.sock"; \
	if $(CLI_RUN) captain services --no-infra >/dev/null 2>&1; then \
		echo "→ captain up — starting serv8 (idempotent): $(SERVICE_TYPES)"; \
		$(CLI_RUN) captain start "$(GROUP_SCOPE)"; \
	else \
		echo "→ captain down — scoped boot: $(GROUP_SCOPE)"; \
		export SENTIN8_SERVICES="$(GROUP_SCOPE)"; \
		$(CLI_RUN) captain start; \
	fi

stop: ## Stop ONLY this group's instances; captain + platform stay up
	@set -a; [ -f $(ROOT_ENV) ] && . $(ROOT_ENV); [ -f $(GROUP_ENV) ] && . $(GROUP_ENV); set +a; \
	export SENTIN8_RUN_DIR="$(TREE_ROOT)/.run"; \
	export SENTIN8_CAPTAIN_SOCK="$(TREE_ROOT)/.run/captain.sock"; \
	if ! $(CLI_RUN) captain services --no-infra >/dev/null 2>&1; then \
		echo "(captain not running — nothing to stop)"; exit 0; \
	fi; \
	keys="$$($(CLI_RUN) captain services --no-infra 2>/dev/null | awk -v types="$(SERVICE_TYPES)" 'BEGIN{split(types,t," "); for(i in t) want[t[i]]=1} want[$$1]{print $$(NF-1)}')"; \
	if [ -z "$$keys" ]; then echo "(no serv8 instances running)"; exit 0; fi; \
	for k in $$keys; do echo "→ stopping $$k"; $(CLI_RUN) captain stop-instance "$$k" || exit 1; done
