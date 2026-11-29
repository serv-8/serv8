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

# The sqlx checked macros build against COMMITTED .sqlx offline caches (the
# platform Makefile build-one convention: builds never connect). Regenerate
# with `make sqlx-prepare` against the live dev database.
sqlx_env = set -a; [ -f ../.env ] && . ../.env; set +a; export SQLX_OFFLINE=true

SERVICES := agent catalog ticket problem cmdb change secops ops supplier csi mcp
SDK_DIR := serv8-sdk
APPS := desk portal admin board approvals

# Build identity stamps (sentin8-build-info README §3): the health payload's
# `version`/`build` fields come from these, so captain's VERSION column is
# populated. Omit them and every instance reports an empty version. The stamps
# ride the SAME shell line as the cargo command - make runs each recipe line in
# its own shell, so a standalone `export` would evaporate. `git rev-parse` runs
# AFTER the `cd` into the repo, so it resolves that repo's own HEAD.
stamp_env = SENTIN8_BUILD_PROFILE=$(if $(RELEASE),release,debug) SENTIN8_GIT_SHA=$$(git rev-parse --short HEAD 2>/dev/null)

.PHONY: help init enroll build build-sdk build-services build-apps test test-apps e2e test-e2e sqlx-prepare clean status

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
