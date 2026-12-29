# PRIME — Precision Irrigation Optimization & Monitoring Engine

PRIME is a lightweight precision-irrigation planning application. It combines a browser dashboard, a dependency-free Python HTTP API and a C++17 command-line calculator to estimate crop water demand, root-zone depletion and field application requirements.

The project is deliberately transparent: the model exposes its assumptions, validates its inputs and returns planning estimates rather than presenting simulated values as live sensor measurements.

## Capabilities

- Estimates crop evapotranspiration with ETc = ET0 × Kc.
- Calculates total available water (TAW) and readily available water (RAW) from soil water capacity, effective root depth and the selected management depletion percentage.
- Projects a 24-hour root-zone depletion after crop water use and effective rainfall.
- Indicates whether the selected depletion trigger has been reached.
- Estimates net refill depth, gross application depth and gross field volume after application-efficiency adjustment.
- Plans up to 30 field zones against a daily water budget, pump delivery rate and operating window.
- Ranks zones using operator priority and projected depletion, with explicit partial allocations and deferred demand when resources are constrained.
- Exports the proposed multi-zone schedule as CSV from the dashboard.
- Projects a seven-day root-zone water balance across the configured zones using supplied daily ET₀ and effective-rain assumptions.
- Identifies immediate and expected trigger dates, approaching zones, crop-stage transitions and first-trigger refill estimates.
- Provides a responsive dashboard, JSON API and native C++17 CLI using the same calculation model.
- Includes validation, API integration tests, C++ tests, CI and a non-root container setup.

## Model and equations

All depletion and irrigation depths are expressed in millimetres.

- Crop evapotranspiration: ETc = ET0 × Kc
- Total available water: TAW = available water capacity × effective root depth
- Readily available water: RAW = TAW × allowable depletion fraction
- Projected depletion: clamp(current depletion + ETc − effective rainfall, 0, TAW)
- Net refill when the trigger is reached: projected depletion
- Gross field application: net refill ÷ application efficiency
- Gross volume: gross depth × area (ha) × 10 m³ per mm-ha

The model treats effective rainfall as available to the root zone over the next 24 hours. When the trigger is not reached, days to trigger is a simple estimate using current ETc and assumes no further effective rainfall. It does not forecast weather, crop-stage changes, runoff, deep percolation, capillary rise or within-field variability.

Crop coefficients, root depth, soil available-water capacity, moisture depletion and application efficiency must be set to representative local values. Crop presets in the dashboard are editable starting points, not universal agronomic recommendations.

## Requirements

- Python 3.11 or newer for the web dashboard and API.
- A C++17 compiler and CMake 3.20 or newer for the native CLI.
- Docker Engine with the Compose plugin is optional.

The Python application uses only the Python standard library. No package installation is required.

## Quick start

### Run the web dashboard

From the repository root:

    python main.py

Open http://127.0.0.1:8080.

Optional environment variables:

- PRIME_HOST — bind address; defaults to 127.0.0.1.
- PRIME_PORT — TCP port; defaults to 8080 and must be between 1 and 65535.
- PRIME_DATABASE_PATH — SQLite database path; defaults to `.data/prime.sqlite3`.

To expose the service on a network, set PRIME_HOST to 0.0.0.0 and place it behind an appropriately configured reverse proxy or trusted network boundary.

### Calculate with the C++ CLI

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug
    cmake --build build --parallel
    ./build/prime-cli --area-ha 2.4 --eto 5.2 --kc 1.15 --root-depth 0.6 --awc 140 --mad 50 --depletion 54 --efficiency 85 --rain 0

On Windows, run build/prime-cli.exe with a single-configuration generator, or build/Debug/prime-cli.exe with Visual Studio.

Run prime-cli --help for all options. Values not supplied use the documented sample defaults.

## API

### Health check

    GET /api/health

Returns service status and application version.

### Operational metrics

    GET /api/metrics

Returns Prometheus text-format counters for completed HTTP requests and latency histograms grouped by a bounded set of method and route labels. Unknown paths are grouped as `/unmatched`; query strings, request bodies and field identifiers are excluded from labels. The metrics registry is in memory and resets when the process restarts. The endpoint is intended for trusted local or reverse-proxy monitoring and does not add authentication to the API. Responses also include an `X-Request-ID` header; a valid caller-supplied ID is preserved, otherwise PRIME generates a random ID. API validation errors include the same ID in their JSON body.

### Operations analytics

    GET /api/analytics?days=14

Returns daily activity counts, recommendation/plan/forecast mix, model-status distribution and the latest saved run. Supported windows are 7, 14 and 30 days. Analytics are calculated only from persisted PRIME run history, with a maximum sample of the 100 most recent records; the response explicitly reports when that sample limit is reached. Estimated volumes are kept separate by run type and must not be added together as delivered water.

### Run history

Each successful recommendation, multi-zone plan and seven-day forecast is stored in a versioned SQLite database. The calculation response includes `record_id` and `recorded_at`.

    GET /api/history?run_type=recommendation&limit=20
    GET /api/history/{record_id}

The dashboard includes a searchable, paginated recent-runs table, CSV export for the matching records, type filtering and record-detail inspection. It loads up to the latest 100 records at a time. The list endpoint accepts an optional `run_type` filter (recommendation, plan or forecast) and a limit from 1 to 100. The detail endpoint returns the original request and complete model result. SQLite `PRAGMA user_version` tracks schema changes; an unknown newer schema is rejected rather than silently downgraded.

History contains operator-submitted field inputs and calculated outputs. On POSIX systems, PRIME creates the SQLite file with owner-only read/write permissions. Keep the API on localhost or behind a trusted reverse proxy with authentication and access controls before shared exposure. Back up the database with a SQLite-aware consistent snapshot that accounts for WAL state; a Docker named volume is persistent storage, not a backup.

### Irrigation recommendation

    POST /api/recommendation
    Content-Type: application/json

Example request:

    {
      "area_ha": 2.4,
      "eto_mm_day": 5.2,
      "crop_coefficient": 1.15,
      "root_depth_m": 0.6,
      "available_water_mm_m": 140,
      "allowable_depletion_pct": 50,
      "current_depletion_pct": 54,
      "efficiency_pct": 85,
      "effective_rain_mm": 0
    }

The response includes decision status, ETc, TAW, RAW, projected depletion, net and gross depth, gross volume, estimated days to trigger, message and model assumptions. Invalid values return HTTP 400 with an error message. JSON request bodies are limited to 64 KB.

### Multi-zone daily plan

    POST /api/plan
    Content-Type: application/json

Example request:

    {
      "zones": [
        {
          "zone_id": "north",
          "zone_name": "North field",
          "crop_name": "Wheat",
          "priority": 5,
          "area_ha": 1.2,
          "eto_mm_day": 5.2,
          "crop_coefficient": 1.15,
          "root_depth_m": 0.6,
          "available_water_mm_m": 140,
          "allowable_depletion_pct": 50,
          "current_depletion_pct": 58,
          "efficiency_pct": 85,
          "effective_rain_mm": 0
        }
      ],
      "water_budget_m3": 1200,
      "pump_capacity_m3_per_hour": 80,
      "operating_start_hour": 6,
      "operating_hours": 12
    }

Each zone contains the same nine numeric fields accepted by `/api/recommendation`, plus a unique `zone_id`, a 1–60 character `zone_name`, an optional `crop_name`, and an integer `priority` from 1 to 5 (5 is highest). Plans accept 1–30 zones.

The scheduler calculates each zone recommendation, then allocates water to triggered zones in descending operator priority, with projected depletion used to order equal-priority zones. Total schedulable volume is the smaller of the stated daily water budget and pump flow multiplied by operating hours. The pump is assumed to serve one zone at a time at a constant flow rate. A zone can be fully scheduled, partially scheduled, deferred, or marked for monitoring. The response reports requested, allocated and unallocated volumes, each zone's estimated gross/net depth, schedule sequence, start/end times and model assumptions.

`operating_start_hour` is decimal local time (for example, 6.5 means 06:30). The operating window must end by 24:00; overnight windows are not supported. This planner does not model pipe hydraulics, pressure, distribution uniformity, concurrent pumps or automatic valve control. Its output is an operational planning proposal, not a controller command.

### Seven-day multi-zone water outlook

    POST /api/forecast
    Content-Type: application/json

Example request:

    {
      "zones": [
        {
          "zone_id": "north",
          "zone_name": "North field",
          "crop_name": "Wheat",
          "priority": 4,
          "area_ha": 1.0,
          "crop_coefficient": 1.15,
          "root_depth_m": 0.6,
          "available_water_mm_m": 140,
          "allowable_depletion_pct": 50,
          "current_depletion_pct": 42,
          "efficiency_pct": 85,
          "crop_stage": "mid_season"
        }
      ],
      "weather_days": [
        {"day_index": 1, "eto_mm_day": 5.2, "effective_rain_mm": 0},
        {"day_index": 2, "eto_mm_day": 5.3, "effective_rain_mm": 0},
        {"day_index": 3, "eto_mm_day": 5.0, "effective_rain_mm": 2},
        {"day_index": 4, "eto_mm_day": 4.8, "effective_rain_mm": 0},
        {"day_index": 5, "eto_mm_day": 5.1, "effective_rain_mm": 0},
        {"day_index": 6, "eto_mm_day": 5.4, "effective_rain_mm": 1},
        {"day_index": 7, "eto_mm_day": 5.2, "effective_rain_mm": 0}
      ]
    }

The forecast accepts 1–30 zone profiles and exactly seven ordered daily weather records. A zone uses its measured or operator-entered soil/crop fields: field area, stage-specific crop coefficient, effective root depth, available water capacity, allowable and current depletion, application efficiency, and crop stage. Priority and crop name are optional metadata. Valid crop-stage labels are initial, development, mid_season, late_season, harvest, and unknown.

To model a planned growth-stage change, add stage_change_day (1–7), next_crop_stage, and next_crop_coefficient to that zone. The supplied next-stage coefficient is applied beginning on the selected day. PRIME does not invent crop-stage coefficients; use locally validated agronomic values.

The output reports each zone's daily projected depletion, ETc, effective rainfall, trigger margin and crop coefficient used. It also identifies zones already at the trigger (Now), the first future trigger day, approaching zones, a daily trigger roll-up and an estimated gross refill volume at the first trigger. The refill estimate assumes a return to field capacity and the declared application efficiency.

This is a no-irrigation trajectory: irrigation events are not applied during the seven-day simulation. ET₀ and effective rainfall are manual scenario inputs, not a live weather forecast. The model does not simulate forecast uncertainty, runoff, infiltration limits, deep percolation, capillary rise, hydraulic constraints or automatic controller operation. Use the outlook as a planning aid and refresh it with local observations.

## Input ranges

| Parameter | Accepted range | Unit |
|---|---:|---|
| Field area | 0.01–100,000 | ha |
| Reference ET0 | 0–30 | mm/day |
| Crop coefficient Kc | 0.1–2.5 | dimensionless |
| Effective root depth | 0.05–3 | m |
| Available water capacity | 20–300 | mm/m |
| Allowable depletion | 10–80 | % of TAW |
| Current depletion | 0–100 | % of TAW |
| Application efficiency | 30–100 | % |
| Effective rainfall | 0–500 | mm |

## Tests

Run Python unit and HTTP integration tests:

    python -m compileall -q main.py prime_engine tests
    python -m unittest discover -s tests -v

Build and test the C++ implementation:

    cmake -S . -B build
    cmake --build build --parallel
    ctest --test-dir build --output-on-failure

GitHub Actions runs the Python suite on Python 3.11, 3.12 and 3.13, and builds/tests the C++17 target.

## Docker deployment

The image runs the standard-library server as a non-root user. It uses a read-only root filesystem, a small temporary filesystem, dropped Linux capabilities and a health check. Docker Compose mounts a named volume at `/data` for durable SQLite run history; direct `docker run` uses `/tmp` unless `PRIME_DATABASE_PATH` is overridden.

    docker compose up --build -d

Then open http://127.0.0.1:8080. Compose binds the published port to 127.0.0.1 by default so the unauthenticated API is not exposed on every host interface. Set PRIME_PUBLISHED_PORT in .env to change the local host port. Example environment settings are in .env.example. For shared access, explicitly configure a trusted reverse proxy with TLS and authentication.

For production internet exposure, terminate TLS at a reverse proxy, apply network-level access controls and configure operational monitoring. The included container is a secure baseline, not a complete managed hosting platform.

## Architecture

- prime_engine/model.py — input validation and deterministic water-balance calculations.
- prime_engine/server.py — HTTP routes, static asset serving, security headers and request instrumentation.
- prime_engine/telemetry.py — thread-safe, bounded-cardinality Prometheus counters and latency histograms.
- prime_engine/store.py — SQLite run-history repository with schema versioning and safe JSON serialization.
- prime_engine/analytics.py — date-windowed operational analytics derived from persisted calculation summaries.
- prime_engine/planner.py — bounded multi-zone ranking and constraint-aware schedule allocation.
- prime_engine/forecast.py — seven-day multi-zone water-balance projection and crop-stage transition handling.
- web/ — responsive scenario, multi-zone, forecast and persisted-run history dashboard.
- web/history.js — safe history rendering and record-detail retrieval using text-only DOM updates.
- web/analytics.js — operational KPI, activity chart and status distribution rendering from the analytics API.
- web/ui.js — accessible section navigation, live local clock and persistent accent-palette preferences.
- web/analytics.js — dynamic, accessible operational charts backed by the analytics API.
- cpp/ — C++17 model and native tests.
- main.py — Python server entry point.
- main.cpp — native CLI entry point.
- tests/ — Python model, planner, forecast, SQLite repository, analytics, history API and HTTP integration tests.
- .github/workflows/ci.yml — automated quality checks.

## Security and operational notes

- The API accepts JSON only and rejects malformed, oversized or out-of-range requests.
- Static routes are allow-listed; arbitrary filesystem paths are not served.
- Response headers include a restrictive Content Security Policy, frame protection, MIME sniffing protection and a permissions policy.
- Access logs use normalized method/route/status fields and a request ID; raw request targets, query strings and request bodies are not logged.
- Request bodies and field data are not written to metric labels.
- `/api/metrics` exposes bounded operational counters and latency histograms; it is in-memory and intended for trusted monitoring access.
- The API has no authentication layer. Run history contains original scenario inputs and calculated outputs; keep the service on localhost or behind a trusted, authenticated reverse proxy before shared exposure.
- No sensor, weather or irrigation-controller integration is implied. The dashboard reports model outputs only.

See SECURITY.md for vulnerability reporting guidance and PLAN.md for project milestones.

## License

No license has been added or changed. All rights remain with the repository owner unless a license is added separately.
