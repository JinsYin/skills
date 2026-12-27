---
name: addyspec
description: "Run addyosmani/agent-skills slash commands and local commands as subcommands: /addyspec <spec|design-to-code|plan|build|quick|fast|test|debug|review|code-simplify|ship|constraints|a11y|webperf> [args]; no subcommand passes through to using-agent-skills."
disable-model-invocation: true
argument-hint: "[command] [args]"
---

# addyspec

`/addyspec [command] [args]` = [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) `/<command> [args]` + local commands; no subcommand passes through to `using-agent-skills`. `npx skills add` installs only that pack's skills; this skill vendors its commands and personas.

Snapshot: upstream `e997ac5` (2026-11-23).

## Dispatch

1. Parse args:
   - First word in table (`planning` = `plan`, upstream Gemini name) → command = row, rest = command's `$ARGUMENTS` (`/addyspec build auto` → `build`, `$ARGUMENTS` = `auto`).
   - Single ASCII token not in table (e.g. `bluid`, `help`) → print table, ask user to pick, stop.
   - Empty or free-form prompt (e.g. `/addyspec`, `/addyspec add dark mode`, non-ASCII text) → pass-through to `using-agent-skills` with original args unchanged.
2. Required skill(s) (row's Skills column, or `using-agent-skills` on pass-through) installed?
   - `design-to-code` (`disable-model-invocation: true`, hidden from available skills): check installed skill dirs (`.agents/skills/design-to-code/SKILL.md` or harness skills dir); missing → stop, print `npx skills add jinsyin/skills --skill design-to-code`.
   - Other skills: check available skills; any missing → stop, name them, print `npx skills add addyosmani/agent-skills`.
3. Execute:
   - Pass-through → invoke `using-agent-skills` directly with original args unchanged.
   - `local` row → read its `references/<command>.md` (if listed) and execute with `$ARGUMENTS`, else invoke row's skill with `$ARGUMENTS` (if `disable-model-invocation: true`, read installed `SKILL.md` and run workflow); apply Supplements.
   - Upstream row → read `references/commands/<command>.md`, execute as upstream `/<command>`, per Adapter and Supplements.

| Command | Does | Skills | Personas |
|---|---|---|---|
| `spec` | `SPEC.md` (or delta `SPEC-<slug>.md`) before code | `spec-driven-development` | — |
| `design-to-code` | Restore UI via `/design-to-code` (`local`) | `design-to-code` | — |
| `plan` | Spec → `tasks/plan.md` + `tasks/todo.md` | `planning-and-task-breakdown` | — |
| `build` | Next task via TDD; `auto` = whole plan without confirmation (auto-approves plan) | `incremental-implementation`, `test-driven-development`, `planning-and-task-breakdown`, `debugging-and-error-recovery`, `doubt-driven-development` | — |
| `quick` | Quick slice logged under `tasks/quick/` (`local`, `references/quick.md`) | `incremental-implementation` | — |
| `fast` | Trivial inline edit, ≤3 files (`local`, `references/fast.md`) | — | — |
| `test` | TDD; Prove-It for bugs | `test-driven-development`, `browser-testing-with-devtools` | — |
| `debug` | Root-cause debugging; fixes via `/addyspec quick` (`local`) | `debugging-and-error-recovery`, `incremental-implementation` | — |
| `review` | Five-axis code review | `code-review-and-quality`, `security-and-hardening`, `performance-optimization` | — |
| `code-simplify` | Simplify, behavior unchanged | `code-simplification`, `code-review-and-quality` | — |
| `ship` | Parallel persona fan-out → GO/NO-GO + rollback plan | `shipping-and-launch` | `code-reviewer`, `security-auditor`, `test-engineer` |
| `constraints` | Quality bar → `CONSTRAINTS.md`; `check` / `guard` / `ratchet` | `constraint-driven-development` | — |
| `a11y` | WCAG 2.2 AA audit | `accessibility-engineering` | `accessibility-auditor` |
| `webperf` | Core Web Vitals audit, web apps only | `performance-optimization` | `web-performance-auditor` |

## Adapter

Command files are upstream verbatim, written for Claude Code plugin install. Translate names; keep every step unless Supplements overrides:

- `agent-skills:<name>` → installed skill `<name>`.
- `/<command>` inside command text (e.g. "run `/spec` first", "re-invoke `/build auto`") → `/addyspec <command>`.
- Persona subagent `<name>` (Agent tool `subagent_type`) → subagent whose instructions are `references/personas/<name>.md` plus inputs command lists. User-defined same-name agent (e.g. `.claude/agents/<name>.md`) wins. No subagent tool → run personas inline, one at a time; merge step unchanged.
- Read-only review/persona subagents (incl. `doubt-driven-development` reviewers) → inline targeted diffs/excerpts and bound review scope to them; built-in read-only subagents lack shell `git diff` and otherwise crawl unrelated files.
- Upstream repo paths: `skills/<name>/…` → installed skill `<name>` dir; `references/<file>.md` → `references/shared/<file>.md` in any installed agent-skills skill.
- Other Claude Code names (`CLAUDE.md`, Agent tool, plan mode) → your harness's equivalent.

## Supplements

Local additions/overrides to commands (preserved by `scripts/sync.sh`; win on conflict):

- **`spec`, `plan`** (incl. `build auto` Step 3): Interview user to confirm any unclear requirement before drafting or finalizing. Run standalone `spec` + `plan` in one session (unless `plan` skipped); recommend fresh session for `/addyspec build`.
- **`spec`**: Phase 0 (`spec/capability-map.md`) slices modules vertically by end-to-end business capability — each module spec spans all layers (frontend, backend, data) needed to verify it — never horizontally by frontend/backend, tech layer, or app directory, because horizontal splits block end-to-end verification until every layer lands (only standalone 0→1 UI restoration and `spec/SPEC-delivery.md` split out). On standalone 0→1 UI restoration (after skeleton/infra, before frontend feature code), guide user to run `/addyspec design-to-code` directly once prototype + `DESIGN.md` ready per `Prototype` (skip `/addyspec plan` and `/addyspec build`).
- **`design-to-code`**: With project `Prototype` convention, verify prototype + `DESIGN.md` ready per `Prototype` (`restyle`: prototype ready, Step 1 authors `DESIGN.md`), else stop and guide to `Prototype` chain. On 0→1 UI restoration, skip `plan`/`build`; once done, route subsequent feature work to `/addyspec spec` + `/addyspec plan` under Visual Freeze (`<app>/scripts/visual-freeze.sh`; `<app>` = repo root or monorepo frontend dir).
- **`plan`** (incl. `build auto` Step 3): Record `Source spec: <path>` at top of `tasks/plan.md`. On standalone 0→1 UI restoration spec, stop and guide user to run `/addyspec design-to-code` directly (skip `plan` and `build`). On 1→2 UI iteration needing `design-to-code` per project `Prototype` convention, put `/addyspec design-to-code` as Stage 1 of `tasks/plan.md` and `tasks/todo.md` (prereq: prototype and `DESIGN.md` ready per `Prototype`). On `design-to-code` frontend, add Visual Freeze to 0→1 post-restoration plans and 1→2 Stage 2+: swap data, wire APIs, add guards only; acceptance checks `<app>/scripts/visual-freeze.sh` exits 0.
- **`build`**: Invoking `/addyspec build` (incl. `auto`/`all`) approves plan. If `tasks/plan.md` exists with unapproved status (not `Approved`/`In Progress`/`Completed`), set status `Approved`; commit uncommitted `tasks/plan.md` (plus `tasks/todo.md` if new/uncommitted) as standalone preparatory commit before Task 1. In `build auto`/`all`, do not pause for plan confirmation — replace upstream Step 4 approval gate (and Step 3 `planning-and-task-breakdown` approval wait) with this auto-approval + commit, then run Step 5 immediately (keep Steps 1–3 and 6 stop-conditions). On `design-to-code` Stage 1, run `/addyspec design-to-code` (follows `design-to-code` Dispatch + Supplement; skip TDD RED→GREEN, no hand-coded UI), commit, tick `tasks/todo.md` + sync `tasks/plan.md`; Stage 2+ obey Visual Freeze.
- **`debug`**: Use `debugging-and-error-recovery` for diagnosis only (reproduce, isolate root cause; apply/commit fixes only via `/addyspec quick`). Report root cause and fix options first; wait for user confirmation before editing files or committing unless explicitly asked to fix directly (fixes often trade off config, behavior, or deployment boundaries). Stop after reporting if diagnose-only or no repo change needed; if fix exceeds quick slice (architectural or multi-module), stop and suggest `/addyspec spec` + `/addyspec plan`. Otherwise, once confirmed (or asked to fix directly), run `/addyspec quick` (follow `references/quick.md`) in this session, seeding `plan.md` with root cause, confirmed fix, scope, and verification check (skip re-interviewing confirmed points).

## Sync

Maintainers refresh snapshot: `scripts/sync.sh [ref]` (default `main`) re-vendors commands, personas, `LICENSE`, rewrites Snapshot line, reports added/removed commands and each command's `agent-skills:` refs; align upstream rows to report, keep `local` rows and `references/<command>.md` unless upstream adds command.
