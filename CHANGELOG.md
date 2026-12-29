# Changelog

All notable changes to PRIME are documented here.

## [1.10.0] - 2026-12-29

### Added
- Searchable run history across saved status, run type, date and record identifier.
- Configurable 10/20/50/100 row pagination with previous/next controls.
- CSV export of the current matching history set with spreadsheet formula-injection protection.
- Clear disclosure when the history table is operating on its latest-100-record API sample.

## [1.9.0] - 2026-12-29

### Added
- Persistent Emerald, Ocean, Sunset and Orchid accent palettes with local preference storage.
- Live local clock and sticky quick navigation across the planning workspace.
- Keyboard skip link, focusable workspace target and active section indication.
- Reduced-motion-aware section and interface transitions.
- Static route tests and CI syntax validation for the workspace UI module.

## [1.8.0] - 2026-12-29

### Added
- Live operations-intelligence dashboard with 7-, 14- and 30-day controls.
- Accessible SVG activity chart, daily calculation KPIs, status distribution and latest-run summary.
- Separate estimated-volume indicators for recommendations, plans and forecasts.
- Automatic refresh after saved runs and periodic background refresh, with real empty/error/loading states.
- CI syntax validation and static-route integration coverage for the analytics module.

## [1.7.0] - 2026-12-29

### Added
- Historical operational analytics API with 7-, 14- and 30-day activity windows.
- Daily run activity, run-type mix, status distribution and latest-record summary derived from persisted calculations.
- Explicit 100-record sample disclosure and separate estimated-volume totals by run type.
- Unit and HTTP integration tests for date boundaries, unsupported records, invalid values and analytics response integrity.

## [1.6.1] - 2026-12-29

### Security
- Restrict the SQLite database file to owner-only read/write permissions on POSIX systems.
- Reject symbolic-link database paths on POSIX systems to reduce path-redirection risk.
- Add a POSIX permission regression test and document run-history data handling.

## [1.6.0] - 2026-12-29

### Added
- Dashboard run-history panel with run-type filtering and recent-record inspection.
- Safe record-detail rendering using DOM text nodes rather than interpolating persisted values as HTML.
- Automatic history refresh after recommendation, schedule and forecast calculations.
- JavaScript syntax validation for the new history module in CI.

## [1.5.0] - 2026-12-29

### Added
- Versioned SQLite repository for persisted recommendation, plan and forecast runs.
- `GET /api/history` with run-type filtering and bounded result limits.
- `GET /api/history/{record_id}` for retrieving an individual stored request/result pair.
- Record IDs and UTC timestamps in successful calculation responses.
- Schema migration, restart durability, concurrency and history API integration tests.
- Named Docker Compose volume for persistent SQLite storage.

### Notes
- The default local database is `.data/prime.sqlite3`; set `PRIME_DATABASE_PATH` to choose another location.
- Run history contains submitted field inputs and model outputs. Network exposure still requires authentication and access control at a trusted perimeter.

## [1.4.0] - 2026-12-29

### Added
- Request correlation IDs using validated caller IDs or generated random identifiers.
- `X-Request-ID` response headers and request IDs in API validation-error payloads.
- Normalized access logging that excludes raw request targets and query-string values.
- Tests for request-ID propagation, invalid-ID replacement and access-log redaction.

## [1.3.0] - 2026-12-29

### Added
- Prometheus-format `/api/metrics` endpoint with completed-request counters and latency histograms.
- Thread-safe in-memory metrics collection with bounded method/route labels and query-string exclusion.
- Unit, concurrency and HTTP integration tests for metrics behavior and response security headers.

### Notes
- Metrics are process-local and reset on restart; export them to a trusted monitoring system for retention.
- The metrics endpoint does not provide authentication. Keep it on localhost or restrict it at a trusted reverse proxy.

## [1.2.0] - 2026-12-24

### Added
- Seven-day multi-zone root-zone water-balance projection through /api/forecast.
- Daily ETc, rainfall, projected depletion, trigger margin and first-trigger refill estimate.
- Operator-defined crop-stage transitions with explicitly supplied next-stage Kc values.
- Forecast risk register, daily roll-up and CSV export in the dashboard.
- Forecast validation, unit tests and HTTP integration coverage.

### Notes
- Forecast weather values are operator-supplied scenario inputs; no live weather provider or sensor integration is included.
- The forecast simulates a no-irrigation trajectory and is a planning aid, not a controller command.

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
