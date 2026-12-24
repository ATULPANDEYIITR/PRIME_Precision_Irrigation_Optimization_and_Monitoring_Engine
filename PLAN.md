# PRIME delivery plan

## Definition of done

- [x] Preserve the initial repository state before implementation.
- [x] Define a single, documented root-zone water-balance model.
- [x] Validate units, numeric inputs, finite values and operational ranges.
- [x] Deliver a usable browser dashboard and local JSON API.
- [x] Retain a working C++17 calculator and establish native tests.
- [x] Add Python unit and HTTP integration tests.
- [x] Add repeatable CI for supported Python versions and C++17.
- [x] Document setup, usage, inputs, equations, architecture and operating assumptions.
- [x] Add container deployment defaults with non-root execution and hardening.
- [ ] Verify the final state from a fresh clone using local build/test commands.
- [ ] Confirm the GitHub Actions run for the final commit has completed successfully.
- [ ] Publish a release tag after the final checks pass.

## Milestones

1. **Baseline and preservation** — inspect the scaffold, record the starting commit and protect it on a backup branch.
2. **Calculation core** — implement a deterministic, bounded model in Python and C++17.
3. **Application interface** — create a responsive dashboard and local API.
4. **Quality and operations** — add tests, CI, container configuration and security controls.
5. **Documentation and release** — document model limits and operating procedures; verify the clean checkout and release process.

## Scope decisions

- Keep the application focused on irrigation planning; do not invent sensor integrations or claim live field monitoring.
- Use the standard library for the Python server to keep setup deterministic and dependency-free.
- Keep the C++ target as a real CLI calculator rather than a placeholder.
- Treat crop preset coefficients as editable starting values; local crop stage and agronomic conditions must govern field use.
