# Changelog

All notable changes to PRIME are documented here.

## [1.1.0] - 2026-12-24

### Added
- Constraint-aware multi-zone planner for up to 30 zones with operator priority, water-budget and pump-window constraints.
- Explicit full, partial, deferred and monitoring outcomes, unallocated-volume accounting and depth estimates.
- `POST /api/plan` with bounded input validation.
- Multi-zone dashboard with dynamic zone configuration, schedule tables and CSV export.
- Multi-zone model and HTTP integration test coverage.

### Changed
- Increased the shared JSON request-body ceiling from 16 KB to 64 KB to support multi-zone plans.
- Updated the application version to 1.1.0.

## [1.0.0] - 2026-12-24

### Added
- Root-zone water-balance recommendation engine with validation and explicit assumptions.
- Responsive browser dashboard for crop demand, soil-water status and irrigation depth/volume.
- Dependency-free Python HTTP API and health endpoint.
- C++17 command-line calculator and native CTest coverage.
- Python unit and HTTP integration tests.
- GitHub Actions CI for Python 3.11–3.13 and C++17.
- Hardened non-root Docker image and Compose deployment configuration.
- Bound the default Compose-published port to localhost to reduce accidental network exposure.
- Setup, API, equations, input limits, architecture and security documentation.
