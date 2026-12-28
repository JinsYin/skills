
## GSD

- Prefer the `gsdspec` skill (`gsdspec --<mode>`) over calling `/gsd:*` directly.
- Resolve `@~/.claude/gsd-core/...` pointers in `/gsd-*` skills under local `.agents/gsd-core/` or `.claude/gsd-core/` before `~/.claude/gsd-core/` (local installs omit home copy).
- Invoke `/ponytail full` upon `plan-phase`, `replan-phase`, `execute-phase`, `code-review`, `--quick` and `--debug` (skip for `--fast`).
- Once `spec-phase`, `discuss-phase`, `plan-phase`, `execute-phase`, `verify-work`, `code-review` or `debug` finishes and commits (direct or via `gsdspec`), invoke `self-improve`, clean runs too: its record Issue keeps below-gate observations later runs count toward weak gate.
