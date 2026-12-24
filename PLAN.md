# PRIME delivery plan

## Definition of done

- [x] Preserve the original repository state on a backup branch.
- [x] Define a single, documented root-zone water-balance model.
- [x] Validate units, numeric inputs, finite values and operational ranges.
- [x] Deliver a responsive browser dashboard and local JSON API.
- [x] Deliver a working C++17 calculator with native tests.
- [x] Add Python model unit tests and HTTP integration tests.
- [x] Add CI for Python 3.11–3.13, C++17, frontend syntax, repository hygiene and container runtime.
- [x] Document setup, usage, API, input limits, equations, architecture, deployment and model limitations.
- [x] Add non-root container deployment configuration with read-only runtime and reduced capabilities.
- [x] Verify a fresh GitHub Actions checkout of the previous single-zone release and confirm all six CI jobs pass.
- [x] Add a bounded multi-zone planner for up to 30 zones, water-budget limits, pump capacity, and sequential operating windows.
- [x] Add explicit priority ordering, partial allocation, unallocated-demand reporting, and plan assumptions.
- [x] Add a dashboard for dynamic zone entry, schedule review, zone-level outcomes and CSV export.
- [x] Add unit and HTTP integration tests for multi-zone constraints and edge cases.
- [x] Add a seven-day multi-zone root-zone water-balance outlook using seven operator-supplied daily ET₀/rainfall records.
- [x] Add optional crop-stage transitions using explicitly supplied next-stage Kc values, first-trigger risk ranking, daily roll-ups and forecast CSV export.
- [x] Add forecast validation, unit tests and HTTP integration coverage.
- [ ] Create backup and release tags. Not completed: the connected GitHub interface did not expose a tag-creation operation.
- [ ] Deploy to a live environment and record its URL. Not completed: no deployment target or credentials were supplied.

## Milestones

1. **Baseline and preservation** — inspect the scaffold and protect the original commit on backup-before-agent.
2. **Calculation core** — implement a deterministic, bounded model in Python and C++17.
3. **Application interface** — create a responsive dashboard and local API.
4. **Quality and operations** — add tests, CI, container configuration and security controls.
5. **Documentation and verification** — document model limitations, run a fresh CI checkout and verify Python, C++, frontend and container behavior.
6. **Advanced operations** — coordinate multiple zones against water and pump limits, provide transparent partial allocation and exportable operating queues.
7. **Forecast operations** — project seven-day zone depletion, identify trigger timing, apply explicit stage-specific Kc transitions, and export traceable forecast detail.
8. **External release** — create release tags and deploy only when the required GitHub tag operation and hosting target/credentials are available.

## Scope decisions

- Keep the application focused on irrigation planning; do not invent sensor integrations or claim live field monitoring.
- Use the Python standard library for deterministic, dependency-free setup.
- Keep the C++ target as a real CLI calculator.
- Treat crop presets and soil values as editable reference inputs. Local crop stage and measured field conditions govern use.
- Bind the default Compose-published port to localhost; require an explicitly configured trusted reverse proxy and authentication for shared exposure.
- Treat the multi-zone schedule as a sequential planning proposal with constant pump flow, not as hydraulic simulation or a control signal.
- The model is not a substitute for agronomic validation. Weather values are supplied by the operator; forecast uncertainty, runoff, deep percolation, capillary rise and spatial variability are not simulated.
