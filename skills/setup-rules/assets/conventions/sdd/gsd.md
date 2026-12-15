
## GSD

- Prefer the `gsdspec` skill (`gsdspec --<mode>`) over calling `/gsd:*` directly.
- Invoke `/ponytail full` upon `plan-phase`, `replan-phase`, `execute-phase`, `code-review`, `--quick` and `--debug` (skip for `--fast`).
- Once `spec-phase`, `discuss-phase`, `plan-phase`, `execute-phase`, `verify-work`, `code-review` or `debug` finishes and commits (direct or via `gsdspec`), invoke `self-improve`, clean runs too: its record Issue keeps below-gate observations later runs count toward weak gate.
- Log prompts to `PROMPTS.md` per Core.
