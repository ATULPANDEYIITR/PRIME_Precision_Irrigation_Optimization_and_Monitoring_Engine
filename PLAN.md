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
- [x] Verify a fresh GitHub Actions checkout of the final commit and confirm all six CI jobs pass.
- [ ] Create backup and release tags. Not completed: the connected GitHub interface did not expose a tag-creation operation.
- [ ] Deploy to a live environment and record its URL. Not completed: no deployment target or credentials were supplied.

## Milestones

1. **Baseline and preservation** — inspect the scaffold and protect the original commit on backup-before-agent.
2. **Calculation core** — implement a deterministic, bounded model in Python and C++17.
3. **Application interface** — create a responsive dashboard and local API.
4. **Quality and operations** — add tests, CI, container configuration and security controls.
5. **Documentation and verification** — document model limitations, run a fresh CI checkout and verify Python, C++, frontend and container behavior.
6. **External release** — create release tags and deploy only when the required GitHub tag operation and hosting target/credentials are available.

## Scope decisions

- Keep the application focused on irrigation planning; do not invent sensor integrations or claim live field monitoring.
- Use the Python standard library for deterministic, dependency-free setup.
- Keep the C++ target as a real CLI calculator.
- Treat crop presets and soil values as editable reference inputs. Local crop stage and measured field conditions govern use.
- Bind the default Compose-published port to localhost; require an explicitly configured trusted reverse proxy and authentication for shared exposure.
- The model is not a substitute for agronomic validation. It does not forecast weather, runoff, deep percolation, capillary rise or spatial variability.
