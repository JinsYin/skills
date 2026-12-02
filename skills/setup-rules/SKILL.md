---
name: setup-rules
description: "Install or update project agent conventions, tool adapters, and sensitive-access guards: `setup-rules` (initial interactive setup), `setup-rules update` (inspect project, suggest additions/refreshes, adjust interactively), `setup-rules auto-update` (silent refresh after `setup-rules` changes, e.g. Skill Workflow sync). Not for reviewing or hand-editing `CLAUDE.local.md`."
---

# setup-rules

Assemble, never author. `assets/catalog.json` owns convention order, summaries, adapters, subagent bundles, proto template, and sensitive defaults. Run all inspection, planning, assembly, config merging, Git sync, and validation via `python3 <skill-dir>/scripts/setup_rules.py` (never hand-merge target configs).

| Mode | Behavior |
|---|---|
| `setup-rules` | Initial/full interactive install |
| `setup-rules update` | Inspect existing setup, suggest additions/refreshes, adjust interactively |
| `setup-rules auto-update` | Silent asset refresh of installed items; no prompts |

## Guardrails

- Wait for user confirmation on `plan` manifest before `apply` (except `auto-update`).
- Never read, print, diff, stage, hash, or edit files inside protected targets (`.env*`, protected dirs/worktrees).
- Sensitive-access guard always enforces all 4 agents (Claude Code, Codex, Cursor, Antigravity: Layer 1 static denies + Layer 2 shared `sensitive-guard.py` hooks + optional `~/` global shim). Read [sensitive-file access controls](references/sensitive-file-access.md) only when explaining mechanics or troubleshooting incompatible configs.
- `cursor_model_policy` constrains Cursor subagent `model`/`effort` only and is independent of `.cursor/agents/` definitions; never invent Superpowers-specific model rules or wrappers.

## Setup (`setup-rules`)

**1. Inspect.** Run `python3 <skill-dir>/scripts/setup_rules.py inspect [--root <path>]` (user path wins; else git root or cwd). `setup-rules` often runs right after initial skill install when evidence is incomplete: display every catalog option; treat `hints` as lightweight annotations, never hide options.

**2. Interview.** State in one line that `Core` is always included (language, safety, Git, CHANGELOG & PROMPTS, skills restore); skip printing `core.md`. Ask at most 4 grouped questions in Round 1:
1. **Optional conventions** (multi-select): list `engineering` and `sdd` groups from `inspect`'s `catalog.conventions` with summaries.
2. **Adapters** (multi-select): list all `catalog.adapters` (note `cursor_model_policy` is independent of `.cursor/agents/`).
3. **Sensitive-access guard**: Default (`.env`, `.env.dev`, `.env.test`, `.env.prod`; + `.worktrees/deploy` & `deploy` branch when `devops` selected), Default + custom opt-outs/additions, or Skip. If `global_shim.status` is `up_to_date`, note already installed; else ask whether to install/refresh recommended `~/` global shim.
4. **Git tracking**: Default (ignore `skills/` under applicable `.<tool>/`, `.agent/`, `.agents/`; ignore `/.worktrees/` if `design`/`devops`; sync `.worktreeinclude` and `.cursor/worktrees.json` when `skills-lock.json` exists) or Custom per directory.

Ask Round 2 only for triggered branches:
- `superpowers` selected → pick `catalog.superpowers_bundles` tools (any combination).
- Sensitive-access custom → collect opt-outs and extra project-relative `files`, `dirs`, or `branches`.
- Git tracking custom → collect per-dir mode (`ignore_skills`, `ignore_all`, `track_all`) and `ignore_worktrees`.

**3. Plan & Confirm.** Pipe config JSON to `python3 <skill-dir>/scripts/setup_rules.py plan [--root <path>] --config-stdin`. If `worktree_branch_offers` non-empty, offer linking each worktree's branch into `branches`. Show compact manifest: outputs, `conflicts`, sensitive targets + `~/` shim + `external_settings`, Git ignores/untracks/warnings, and skills-lock worktree sync. Done when user confirms manifest and every listed conflict.

**4. Apply & Report.** Pipe confirmed config JSON to `python3 <skill-dir>/scripts/setup_rules.py apply [--root <path>] --config-stdin [--overwrite | --overwrite-paths <p1,p2>]`. Stop and surface `validation.failures` if `ok` is false. Report changes, protected targets, `validation`, `warnings`, `limitations`, and Git decisions; if `skills_ignored` true, point to Core's `### Skills` restore command and suggest installing [skills-wrapper](https://github.com/JinsYin/skills-wrapper) (`npm i -g skillsw`, `npx skillsw@latest`, or project `./skillsw`).

## Update (`setup-rules update`)

**1. Inspect.** Run `python3 <skill-dir>/scripts/setup_rules.py inspect [--root <path>]`. If `has_claude_local` false, report uninitialized and offer `setup-rules`.

**2. Review & Ask.** Present compact digest from `inspect`:
- Installed conventions (plus preserved `custom_h2_sections`), adapters, Superpowers bundles, sensitive-access state, and `drift`.
- Inferred `suggestions` (conventions hinted by `skills-lock.json`/paths, Superpowers bundles for existing `.<tool>/`, legacy proto template path, legacy sensitive migration, missing/outdated `~/` shim, DevOps deploy targets, skills-lock worktree sync).
- Remaining unselected catalog items.

Ask how user wants to proceed: refresh installed only, apply suggested additions + refresh, or customize (add/remove conventions, adapters, sensitive targets, Git tracking). Clarify ambiguous custom items before planning.

**3. Plan & Confirm.** Run `plan --config-stdin` with `preserve_custom_sections: true`, `ensure_root_docs: false` (unless user asks to bootstrap missing root docs), `git_tracking.mode: "skip"` (unless user opts into Git sync or custom), and `remove_paths` only for files user explicitly chose to delete. Confirm manifest, conflicts, and deletions before writing.

**4. Apply & Report.** Run `apply --config-stdin [--overwrite | --overwrite-paths <p1,p2>]`. Report as Setup 4, plus `kept_custom_h2_sections` and any `deleted` files.

## Auto-update (`setup-rules auto-update`)

Refresh installed items from current assets without asking: pre-authorizes overwrites and legacy sensitive-access auto-upgrade (including `~/` global shim when sensitive access is installed), overriding ask/confirm steps. Skips interview, Git tracking edits, and `CLAUDE.md`/`AGENTS.md` creation.

**1. Run.** `python3 <skill-dir>/scripts/setup_rules.py auto-update [--root <path>]` (stops if `CLAUDE.local.md` missing; keeps unmatched H2 sections appended last; skips and reports unparseable configs or incompatible Codex policies).

**2. Report.** Summarize `written`, `unchanged`, `kept_custom_h2_sections`, `migrated_legacy_sensitive`, `skipped_errors`, `validation`, and `limitations`.

## Config JSON Schema (`plan` / `apply`)

`core` always included. When `sensitive.enabled: true`, omitted `filenames`/`dirs`/`branches` default from `catalog.json` (with DevOps deploy targets); pass `[]` to opt out. `git_tracking.mode` accepts `"default"`, `"custom"`, or `"skip"`.

```json
{
  "conventions": ["core", "design", "devops", "addy"],
  "preserve_custom_sections": false,
  "adapters": ["cursor_general_purpose", "cursor_model_policy", "antigravity"],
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
  "remove_paths": []
}
```
