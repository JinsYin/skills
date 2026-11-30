---
name: setup-rules
description: "Conduct an interactive interview, then install selected agent conventions, adapters, `skillsw`, and sensitive-access restrictions into a project; `update` refreshes installed items without prompting. Use when the user asks to set up agent rules, or run `update` after `setup-rules` conventions change (e.g. Skill Workflow sync). Not for reviewing or hand-editing `CLAUDE.local.md`."
---

# setup-rules

Assemble, never author. Conventions live verbatim in `assets/conventions/`; concatenate selected files byte-for-byte in the fixed order. Merge sensitive-access controls (policy manifest, native denies, and guard hooks) without replacing unrelated settings.

Modes: `setup-rules` → Workflow; `setup-rules update` → Update.

Workflow requires an interactive interview: ask, wait, clarify, and confirm the final manifest before writing. Never infer optional selections from project evidence or defaults. Ask at most four focused questions per round; leave ambiguous items pending.

| Category | Source | Target | Condition |
|---|---|---|---|
| Conventions | `assets/conventions/**/*.md` | `CLAUDE.local.md` | core required; others independently selectable |
| Subagents | `assets/adapters/<tool>/agents/` | `.<tool>/agents/` | per tool/workflow |
| Cursor adapter | `assets/adapters/cursor/rules/`, `assets/adapters/cursor/hooks/`, `assets/adapters/cursor/hooks.json` | `.cursor/rules/`, `.cursor/hooks/`, `.cursor/hooks.json` | independently selectable |
| Antigravity adapter | `assets/adapters/antigravity/gemini.md` | `GEMINI.md` | independently selectable |
| skillsw | `assets/skillsw` | `skillsw` (project root, executable) | independently selectable |
| Sensitive-access guard | `assets/hooks/sensitive-guard.py`, `references/sensitive-file-access.md` | `.agents/sensitive-access.json`, `.agents/hooks/sensitive-guard.py`, native configs, project hooks, optional `~/` global shim | default set, DevOps worktree/branch when DevOps selected, plus optional extras |
| Prototype template | `assets/templates/proto/AGENTS.md` | `.worktrees/proto/products/prototype/AGENTS.md` | when Design is selected and worktree exists |

Convention order is fixed: core → design → vibecoding → karpathy → devops → gsd → matt → addy → superpowers. Skip unselected files.

Convention files:

- `assets/conventions/core.md`
- `assets/conventions/design.md`
- `assets/conventions/vibecoding.md`
- `assets/conventions/karpathy.md`
- `assets/conventions/devops.md`
- `assets/conventions/sdd/gsd.md`
- `assets/conventions/sdd/matt.md`
- `assets/conventions/sdd/addy.md`
- `assets/conventions/sdd/superpowers.md`

Subagent bundles:

| Agent bundle | Source | Project target | Condition |
|---|---|---|---|
| Cursor general-purpose | `assets/adapters/cursor/agents/general-purpose.md` | `.cursor/agents/general-purpose.md` | independently selectable |
| Superpowers agents | `assets/adapters/<tool>/agents/superpowers-*` | `.<tool>/agents/` | only when Superpowers is selected |

Cursor adapter mapping:

| Adapter file | Project target |
|---|---|
| `assets/adapters/cursor/rules/subagent-model-policy.mdc` | `.cursor/rules/subagent-model-policy.mdc` |
| `assets/adapters/cursor/hooks/enforce-subagent-model.sh` | `.cursor/hooks/enforce-subagent-model.sh` |
| `assets/adapters/cursor/hooks.json` | merged into `.cursor/hooks.json` |

The Cursor adapter constrains Cursor subagent `model` and `effort` only. It is not Superpowers-specific; SDD is merely one workflow that may create Cursor subagents. Its selection is independent from agent definitions under `assets/adapters/cursor/agents/`. Do not create a Superpowers-specific model rule, command, wrapper, or model profile directory.

The Antigravity adapter copies `assets/adapters/antigravity/gemini.md` to the project-root `GEMINI.md`. The file contains general, composable rules.

`skillsw` wraps `npx skills`: `./skillsw clean install` prunes stale skills, then restores from `skills-lock.json`; `clean`/`install` run either half; project-level `update [<skills...>]` reinstalls lock entries via `add --agent`; other args pass through.

## Workflow

**1. Locate project root.** Git root, else working directory; user-given path wins.

**2. Start the interview with Core.** Print `assets/conventions/core.md` in full. Ask whether to include optional conventions (Design, Vibecoding, Karpathy, DevOps, GSD, Matt, Addy and Superpowers), briefly summarize each, and offer GSD/Addy/Superpowers only when used. Wait for the response.

**3. Ask about Cursor general-purpose.** Independently ask whether to install `assets/adapters/cursor/agents/general-purpose.md` to `.cursor/agents/general-purpose.md`.

**4. If Superpowers was selected, ask about its subagents.** Offer only bundles with files under `assets/adapters/<tool>/agents/`; allow any combination, and copy each match to `.<tool>/agents/`.

**5. If Cursor subagents are in scope from the interview, ask about the Cursor adapter.** Explain that it installs the model/effort rule and fail-closed hook for every Cursor subagent.

**6. Ask about the Antigravity adapter.** Ask whether to install `assets/adapters/antigravity/gemini.md` as the project-root `GEMINI.md`.

**7. Ask about skillsw.** Independently ask whether to install `assets/skillsw` as project-root `skillsw`.

**8. Collect sensitive targets.** Preselect bare filenames `.env`, `.env.dev`, `.env.test`, `.env.prod`; when DevOps selected, also preselect dir `.worktrees/deploy` and branch `deploy`. Remove preselected items only by explicit opt-out. Ask for extra project-relative files, dirs/worktrees, or branches (offer linking checked-out branch when supplied dir is git worktree), plus whether to install recommended `~/` global hook shim (blocks launches inside protected worktrees). Leave protected contents untouched. Follow [sensitive-file access controls](references/sensitive-file-access.md).

**9. Ask about Git tracking.** Default for each applicable `.<tool>/`, `.agent/` (Antigravity) and `.agents/`: track all except its `skills/` subtree—add those exact directories to `.gitignore`, untrack their tracked files (keeps `.agents/sensitive-access.json`, `.agents/hooks/`, `.agents/hooks.json`, `.codex/hooks.json` tracked). If Design or DevOps selected, also add `/.worktrees/` to `.gitignore`. Ask only: keep default, or custom per directory; use custom only when user asks. If `skills-lock.json` exists and skills end up ignored, also plan these skills-lock entries:
   - Keep `skills-lock.json` tracked and `git add` it; restores rebuild skills from it.
   - Add this block to `.worktreeinclude` so Claude Code/Codex copy skills into new worktrees; copying `.claude/skills/` too would stop Claude Code reading main checkout's. Entry exists uncommented → add comment:

     ```gitignore
     # Copy installed skills to new worktrees; omit .claude/skills/ so Claude Code reads the main checkout's
     /.agents/skills/
     ```
   - `.cursor/` in scope → add `mkdir -p .agents && cp -R "$ROOT_WORKTREE_PATH/.agents/skills" .agents/` to `.cursor/worktrees.json` `setup-worktree-unix`.

**10. Confirm the manifest.** List outputs, sensitive targets (`.agents/sensitive-access.json`, project hooks, optional `~/` global shim), external settings, per-directory Git choices, exact ignore entries, tracked removals, and step 9 skills-lock entries. Confirm before writing.

**11. Assemble and write `CLAUDE.local.md`.** Always replace it with the selected files in fixed order; do not read or preserve the old file. Add the trailing blank line and verify the result matches the selected concatenation.

**12. Install selected subagents, adapters, and rules.** Copy only selected agent files and exact adapter mappings; never recursively copy an `assets/adapters/<tool>/` directory. Create target directories if needed and copy files byte-for-byte. For the Antigravity adapter, copy `assets/adapters/antigravity/gemini.md` to the project-root `GEMINI.md`. For skillsw, copy `assets/skillsw` to project-root `skillsw` and `chmod +x` it. If Design was selected and `.worktrees/proto` exists, copy `assets/templates/proto/AGENTS.md` to `.worktrees/proto/products/prototype/AGENTS.md`. Merge the selected Cursor hook into an existing `.cursor/hooks.json` without dropping unrelated hooks. Before replacing a different existing file, show the conflict and ask for confirmation; never silently overwrite active edits or delete unrelated files.

**13. Apply Git decisions.** Add confirmed ignore entries and run `git rm -r --cached` on declined tracked files, preserving local files and unrelated rules. Apply step 9 skills-lock entries, merging into existing `.worktreeinclude`/`.cursor/worktrees.json` without dropping lines or commands. Stop for unmanaged active files; never rewrite history, delete worktree files, or commit/push without authorization.

**14. Install sensitive-access guard.** Write `.agents/sensitive-access.json`, install `.agents/hooks/sensitive-guard.py`, and merge Layer 1 static denies, Layer 2 project hooks, and confirmed `~/` global shim per [sensitive-file access controls](references/sensitive-file-access.md). Preserve unrelated or stricter settings; stop on incompatible policy. Report limitations per reference.

**15. Ensure `CLAUDE.md` and `AGENTS.md`.** Leave existing files unchanged. Otherwise create `CLAUDE.md` with only `# Project Conventions`, and `AGENTS.md` with exactly:

```text
@CLAUDE.local.md
@CLAUDE.md
```

**16. Validate and report.** Parse changed JSON/TOML, run `python3 -m py_compile` and synthetic smoke checks on `sensitive-guard.py`, and test ignore matching without reading secrets. Report selections, changes, protected targets, limitations, Git decisions, and conflicts; if skills are ignored, point to Core's `### Skills` restore command for fresh clones.

## Update

Refresh installed items from current assets without asking: invoking `update` pre-authorizes overwrites and legacy sensitive-access auto-upgrade (including `~/` global shim when sensitive access is installed), overriding every ask, confirm, or stop-and-ask step in Workflow and the reference. New selections need full `setup-rules`. Skip Workflow steps 2–10, 13, 15.

**1. Root.** As Workflow 1; stop if `CLAUDE.local.md` is missing.

**2. Detect.** Match `CLAUDE.local.md` H2s to convention first H2s; existing targets mark installed subagents/adapters/`skillsw`; existing `.agents/sensitive-access.json` or legacy static denies mark sensitive-access guard installed. Keep every unmatched H2 section, appended last in original order, so no user content is lost.

**3. Write.** Diff targets against assets and skip identical ones. Rebuild `CLAUDE.local.md` in fixed order plus kept sections; copy agents/adapters/`skillsw` byte-for-byte, keeping `skillsw` executable; if Design was selected and `.worktrees/proto` exists, refresh `.worktrees/proto/products/prototype/AGENTS.md` from `assets/templates/proto/AGENTS.md`; replace only matching entries for installed skill hooks (`enforce-subagent-model.sh`, `sensitive-guard.py`) without dropping unrelated hooks; when sensitive-access guard is installed, run `Update migration` in [sensitive-file access controls](references/sensitive-file-access.md). On unparseable config or incompatible policy, skip and report that target.

**4. Report.** As Workflow 16, plus overwritten files, kept unmatched sections, and skipped targets.
