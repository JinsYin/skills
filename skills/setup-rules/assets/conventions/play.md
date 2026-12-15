
## Play

### Demo Execution

- Go straight from prompt to runnable demo: skip SDD specs/plans/tickets, TDD, `/ponytail`, Visual Freeze, and container/CI/K8s delivery ceremony; ask briefly only when core demo flow ambiguous.
- Keep every demo path end-to-end interactive and self-contained: unless real backend or external service requested, close flows with in-memory/local state or mocks preloaded with realistic Chinese domain data—no dead controls, blank states, or `TODO` placeholders.

### UI & Boundary

- Follow `ui-ux-best-practices` when installed; draw from `proto` branch `products/` when available, iterating UI freely without Visual Freeze.
- Skip root `CHANGELOG.md` and `PROMPTS.md` updates unless requested (overrides Core).
- Keep `play` branch isolated for demo exploration; never merge `play` into `main`/`master` unless instructed.
