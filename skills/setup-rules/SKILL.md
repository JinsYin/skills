---
name: setup-rules
description: "Install or update project agent conventions, tool adapters, and sensitive-access guards: `setup-rules` (initial interactive setup), `setup-rules update` (inspect project, suggest additions/refreshes, adjust interactively), `setup-rules auto-update` (silent refresh after `setup-rules` changes, e.g. Skill Workflow sync), `setup-rules prototype` (`proto` worktree prototype preset), `setup-rules showcase` (`play` worktree showcase/demo preset). Not for hand-editing `AGENTS.md` or rule files."
---

# setup-rules

Assemble, never author. `assets/catalog.json` owns convention order, summaries, agent adapters, Cursor extras, subagent bundles, worktree presets, and sensitive defaults. Root keeps only `AGENTS.md` (`# Project Conventions`, headed by managed rules-first bullet mapping selected base agents to their rules paths with read-if-absent fallback); `# Agent Conventions` writes per selected base agent (`claude` → `.claude/rules/conventions.md`, `codex` → `.codex/config.toml` `developer_instructions`, `cursor` → `.cursor/rules/conventions.mdc`, `antigravity` → `.agent/rules/conventions.md` + `.agent/rules/antigravity.md` `# Antigravity Conventions`). Run all inspection, planning, assembly, config merging, legacy migration, Git sync, and validation via `python3 <skill-dir>/scripts/setup_rules.py` (never hand-merge target configs).

| Mode | Behavior |
|---|---|
| `setup-rules` | Initial/full interactive install |
| `setup-rules update` | Inspect setup, suggest additions/refreshes/migrations, adjust interactively |
| `setup-rules auto-update` | Silent asset refresh & legacy root/heading migration (cascades to initialized `proto`/`play` worktrees); no prompts |
| `setup-rules prototype` | Preset `proto` branch/worktree setup (`Core` + `Prototype`), isolated from main `.worktreeinclude` skills, auto-committed |
| `setup-rules showcase` | Preset `play` branch/worktree setup (`Core` + `Showcase`), isolated from main `.worktreeinclude` skills, auto-committed |

## Guardrails

- Wait for user confirmation on `plan` manifest before `apply` (except `auto-update`).
- Never read, print, diff, stage, hash, or edit files inside protected targets (`.env*`, protected dirs/worktrees).
- Sensitive-access guard always enforces all 4 agents (Claude Code, Codex, Cursor, Antigravity: Layer 1 static denies + Layer 2 shared `sensitive-guard.py` hooks + optional `~/` global shim). Read [sensitive-file access controls](references/sensitive-file-access.md) only when explaining mechanics or troubleshooting incompatible configs.
- `cursor_model_policy` constrains Cursor subagent `model`/`effort` only and is independent of `.cursor/agents/` definitions; never invent Superpowers-specific model rules or wrappers.

## Setup (`setup-rules`)

**1. Inspect.** Run `python3 <skill-dir>/scripts/setup_rules.py inspect [--root <path>]` (user path wins; else git root or cwd). `setup-rules` often runs right after initial skill install when evidence is incomplete: display every catalog option; treat `hints` as lightweight annotations, never hide options.

**2. Interview.** State in one line that `Core` is always included (language, safety, Git, CHANGELOG & PROMPTS, skills restore) and root keeps only `AGENTS.md` (`# Project Conventions`); skip printing `core.md`. Ask at most 4 grouped questions in Round 1:
1. **Optional conventions** (multi-select): list `vibecoding`, `engineering`, and `sdd` groups from `inspect`'s `catalog.conventions` with summaries.
2. **Agent adapters** (multi-select, require ≥1): list only `group: "agent"` adapters (`claude`, `codex`, `cursor`, `antigravity`) from `catalog.adapters`.
3. **Sensitive-access guard**: Default (`.env`, `.env.dev`, `.env.test`, `.env.prod`; + `.worktrees/deploy` & `deploy` branch when `devops` selected), Default + custom opt-outs/additions, or Skip. If `global_shim.status` is `up_to_date`, note already installed; else ask whether to install/refresh recommended `~/` global shim.
4. **Git tracking**: Default (ignore `skills/` under applicable `.<tool>/`, `.agent/`, `.agents/`; narrow legacy `.agent/` ignore when `antigravity` selected; ignore `/.worktrees/` if `prototype`/`devops`; sync `.worktreeinclude` and `.cursor/worktrees.json` when `skills-lock.json` exists) or Custom per directory.

Ask Round 2 only for triggered branches:
- `cursor` selected → pick optional `group: "cursor_extra"` adapters (`cursor_general_purpose`, `cursor_model_policy`).
- `superpowers` selected → pick `catalog.superpowers_bundles` tools (any combination).
- Sensitive-access custom → collect opt-outs and extra project-relative `files`, `dirs`, or `branches`.
- Git tracking custom → collect per-dir mode (`ignore_skills`, `ignore_all`, `track_all`) and `ignore_worktrees`.

**3. Plan & Confirm.** Pipe config JSON to `python3 <skill-dir>/scripts/setup_rules.py plan [--root <path>] --config-stdin`. If `worktree_branch_offers` non-empty, offer linking each worktree's branch into `branches`. Show compact manifest: outputs/deletions, `conflicts`, sensitive targets + `~/` shim + `external_settings`, Git ignores/untracks/warnings, and skills-lock worktree sync. Done when user confirms manifest and every listed conflict.

**4. Apply & Report.** Pipe confirmed config JSON to `python3 <skill-dir>/scripts/setup_rules.py apply [--root <path>] --config-stdin [--overwrite | --overwrite-paths <p1,p2>]`. Stop and surface `validation.failures` if `ok` is false. Report changes, protected targets, `validation`, `warnings`, `limitations`, and Git decisions; if `skills_ignored` true, point to Core's skills restore command (`npx -y github:jinsyin/skillsw install --clean`).

## Update (`setup-rules update`)

**1. Inspect.** Run `python3 <skill-dir>/scripts/setup_rules.py inspect [--root <path>]`. If `initialized` false, report uninitialized and offer `setup-rules`.

**2. Review & Ask.** Present compact digest from `inspect`:
- Installed conventions (legacy `Design`/`Proto`/`Play`/`Vibe Coding` headings auto-mapped to `Prototype`/`Showcase`, plus preserved `custom_h2_sections`), adapters (`agent` + `cursor_extra`), Superpowers bundles, sensitive-access state, `legacy_root_docs`, and `drift`.
- Inferred `suggestions` (legacy root migration incl. `skillsw`, conventions hinted by `skills-lock.json`/paths, Superpowers bundles for existing `.<tool>/`, uninitialized/legacy `proto` worktree, legacy sensitive migration, missing/outdated `~/` shim, DevOps deploy targets, skills-lock worktree sync).
- Remaining unselected catalog items.

Ask how user wants to proceed: refresh/migrate installed only, apply suggested additions + refresh, or customize (add/remove conventions, agent adapters, Cursor extras, sensitive targets, Git tracking). Legacy `CLAUDE.local.md` migration defaults to all 4 base agents unless user customizes. Clarify ambiguous custom items before planning.

**3. Plan & Confirm.** Run `plan --config-stdin` with `preserve_custom_sections: true`, `ensure_root_docs: false` (unless user asks to bootstrap missing `AGENTS.md`), `git_tracking.mode: "skip"` (`"default"` when user opts into Git sync or legacy migration adds tool dirs with `skills-lock.json`), and `remove_paths` for deselected file adapters (`.claude/rules/conventions.md`, `.cursor/rules/conventions.mdc`, `.agent/rules/conventions.md`, `.agent/rules/antigravity.md`, Cursor extras; omit `.codex/config.toml`—deselecting `codex` strips managed `developer_instructions`). Confirm manifest, conflicts, and deletions before writing.

**4. Apply & Report.** Run `apply --config-stdin [--overwrite | --overwrite-paths <p1,p2>]`. Report as Setup 4, plus `kept_custom_h2_sections` and any `deleted` files.

## Auto-update (`setup-rules auto-update`)

Refresh installed items from current assets without asking: pre-authorizes overwrites, syncs `AGENTS.md` rules-first bullet, legacy rule & heading migration (`CLAUDE.local.md` → all 4 base agents; `CLAUDE.md` promoted over `@CLAUDE*` stub to `AGENTS.md`; root `GEMINI.md` & `.agent/GEMINI.md` → `.agent/rules/conventions.md` + `.agent/rules/antigravity.md`; root `skillsw` removed; `## Design`/`## Proto` → `## Prototype`, `## Play` → `## Showcase`, `## Vibe Coding` dropped; legacy files deleted), and legacy sensitive-access auto-upgrade (including `~/` global shim when sensitive access installed). Skips interview and fresh `AGENTS.md` bootstrap.

**1. Run.** `python3 <skill-dir>/scripts/setup_rules.py auto-update [--root <path>]` (stops if `initialized` false; keeps unmatched H2 sections appended last; skips and reports unparseable configs, custom `AGENTS.md`/`GEMINI.md`/`.agent/GEMINI.md`/`skillsw` conflicts, or incompatible Codex policies).

**2. Report.** Summarize `written`, `unchanged`, `deleted`, `kept_custom_h2_sections`, `migrated_legacy_root_docs`, `migrated_legacy_sensitive`, `worktree_updates` (when `proto`/`play` worktrees exist), `skipped_errors`, `validation`, and `limitations`.

## Worktree Presets (`setup-rules prototype` / `setup-rules showcase`)

**1. Inspect.** Run `python3 <skill-dir>/scripts/setup_rules.py quick-inspect --mode <prototype|showcase> [--root <path>]`. Runs in-place on `<branch>` (`proto` / `play`), reuses existing `<branch>` worktree, or targets `<main-root>/.worktrees/<branch>`.

**2. Ask Base (only when `needs_base_choice` true).** `<branch>` missing locally and on `origin` in repo with commits → ask 1 question: base `<branch>` on `--orphan` (empty branch) or current `HEAD`? Else skip (`default_base` = `orphan` on 0-commit repo).

**3. Plan & Confirm.** Run `python3 <skill-dir>/scripts/setup_rules.py quick-plan --mode <prototype|showcase> [--base <orphan|head>] [--root <path>]` (add `--adapters <a,b>` only on explicit user override; else inherits main checkout adapters—or all 4 base agents when main checkout is uninitialized/legacy—plus `.env*` sensitive guard). Show compact manifest: `worktree` action/base/path, `main_repo_ops` (`/.worktrees/` in `.gitignore`; `.cursor/worktrees.json` `proto|play` exclusion, main `.worktreeinclude` untouched for other worktrees), `conventions`, `adapters`, sensitive targets + `~/` shim + `external_settings`, `skills_isolation` (local `.claude/skills/` dir blocking Claude Code main-checkout fallback, unowned `.agents/skills/` cleanup, no `.worktreeinclude` on `<branch>`), `conflicts`/deletions, and `auto_commit` on `<branch>`. Done when user confirms manifest and every conflict/deletion.

**4. Apply & Report.** Run `python3 <skill-dir>/scripts/setup_rules.py quick-apply --mode <prototype|showcase> [--base <orphan|head>] [--root <path>] [--overwrite | --overwrite-paths <p1,p2>]`. Stop and surface `validation.failures` if `ok` false. Report worktree path & branch, `auto_commit` (`commit`, `message`, `paths`), `main_repo_written`, `skills_isolation` (install worktree-specific skills inside `<target_root>` on demand), protected targets, `validation`, `warnings`, and `limitations`.

## Config JSON Schema (`plan` / `apply`)

`core` always included; `adapters` requires ≥1 base agent (`claude`, `codex`, `cursor`, `antigravity`). When `sensitive.enabled: true`, omitted `filenames`/`dirs`/`branches` default from `catalog.json` (with DevOps deploy targets); pass `[]` to opt out. `git_tracking.mode` accepts `"default"`, `"custom"`, or `"skip"`.

```json
{
  "conventions": ["core", "prototype", "devops", "addy"],
  "preserve_custom_sections": false,
  "adapters": ["claude", "codex", "cursor", "antigravity", "cursor_general_purpose", "cursor_model_policy"],
  "superpowers_bundles": ["claude", "codex", "cursor"],
  "sensitive": {
    "enabled": true,
    "filenames": [".env", ".env.dev", ".env.test", ".env.prod"],
    "files": [],
    "dirs": [".worktrees/deploy"],
    "branches": ["deploy"],
    "global_shim": true
  },
  "git_tracking": {
    "mode": "default",
    "per_dir": {".agents": "ignore_skills"},
    "ignore_worktrees": null
  },
  "ensure_root_docs": true,
  "migrate_legacy_root": true,
  "remove_paths": []
}
```
