
## Addy

- Commit after `spec-driven-development`, `planning-and-task-breakdown`, `incremental-implementation`, `test-driven-development` or `code-simplification`.
- Invoke `/ponytail full` upon `planning-and-task-breakdown`, `incremental-implementation`, `test-driven-development`, `code-simplification` and quick slices (skip for trivial fast edits).
- Once `incremental-implementation` (planned tasks only; skip for quick slices and trivial fast edits) or `code-simplification` finishes and commits, invoke `self-improve`, clean runs too: its record Issue keeps below-gate observations later runs count toward weak gate.
- 0→1 with UI: after project skeleton and infrastructure, before frontend feature code, run standalone UI restoration — `/addyspec spec` (`spec-driven-development`), then once prototype and `DESIGN.md` ready per `Design`, run `/design-to-code` directly (skip `/addyspec plan` and `/addyspec build`).
- 1→2 with UI (new page or look `DESIGN.md` lacks, per `Design`): run `/addyspec spec` and `/addyspec plan`, setting `/design-to-code` as Stage 1 of `tasks/plan.md` and `tasks/todo.md` (prereq: prototype and `DESIGN.md` ready per `Design`); `/addyspec build` runs Stage 1 via `design-to-code` workflow (skip TDD RED→GREEN; no hand-coded UI), commits, ticks `tasks/todo.md` + syncs `tasks/plan.md`. Other 1→2 UI changes skip `/design-to-code` per `Design`.
- Plans/tasks after `/design-to-code` (0→1 feature plans, 1→2 Stage 2+) enforce `Design` Visual Freeze: swap data, wire APIs, add guards only; acceptance requires `scripts/visual-freeze.sh` exit 0.
- First SPEC involves deployment/delivery → split delivery into standalone stage after all business features complete: `spec-driven-development` (`spec/SPEC-delivery.md`) → `planning-and-task-breakdown` → `incremental-implementation`.
- Active plan lives in `tasks/plan.md`, tasks in `tasks/todo.md`; archive completed pairs to `tasks/done/<module>-plan.md` and `tasks/done/<module>-todo.md`; quick slices live under `tasks/quick/` (`README.md` index, `<YYMMDD-xxx>-<slug>/plan.md` and `summary.md`).
- In `incremental-implementation`: planned tasks tick `tasks/todo.md` (`- [x]`) and sync `tasks/plan.md` status + summary; quick slices record under `tasks/quick/`, leaving `tasks/plan.md` and `tasks/todo.md` untouched; verify browser tasks via `browser-testing-with-devtools`.
- Record user prompts to `PROMPTS.md` before final commit (else on completion) of skills with source `addyosmani/agent-skills` or `jinsyin/skills` in `skills-lock.json`.
