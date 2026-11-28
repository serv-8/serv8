# Changelog

All notable changes to the serv8 vertical are recorded here. The format
follows Keep a Changelog; the version tracks `VERSION` and the platform
release carriers.

## [1.0.0]

### Added

- The serv8 vertical definition: eleven services covering the fourteen FitSM
  processes plus the governance layer and the MCP surface.
- `README.md` (vertical overview), `DESIGN.md` (vertical Detailed Design
  Document), `BUSINESS.md` (Business Requirements Document including the
  BR-* requirement traceability matrix).
- `BACKLOG.md` (vertical delivery backlog: every open story for every
  service, with priority, estimate, status, and the design section it
  implements).
- `catalog.json` captain catalogue entries for every service.
- The eleven service repositories, each an independent workspace under the
  `Serv8-dev` organisation: `serv8-agent`, `serv8-catalog`, `serv8-ticket`,
  `serv8-cmdb`, `serv8-change`, `serv8-problem`, `serv8-ops`, `serv8-secops`,
  `serv8-supplier`, `serv8-csi`, `serv8-mcp`.
- `serv8-sdk`: the `serv8` namespace facade and the eleven contract crates.
- `scripts/scaffold.sh`, `scripts/sqlcheck.sh` and `scripts/gen.py`: the
  generators that emit a service's common modules and validate a migration
  against the live development database.
