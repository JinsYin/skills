# Sensitive-file access controls

Single policy manifest (`.agents/sensitive-access.json`) enforced across two layers: Layer 1 native static denies (indexing, Tab, built-in tools, Codex OS sandbox) and Layer 2 shared fail-closed `PreToolUse` guard (shell, patch, MCP, git branch reads, cross-worktree launches).

## Policy manifest

Canonical targets live in project-root `.agents/sensitive-access.json` (Git-tracked):

```json
{
  "version": 1,
  "filenames": [".env", ".env.dev", ".env.test", ".env.prod"],
  "files": [],
  "dirs": [],
  "branches": []
}
```

### Rules

- Default `filenames`: `.env`, `.env.dev`, `.env.test`, `.env.prod` (bare names, any depth); remove only by explicit opt-out. Keep explicit names—never broaden to `.env*`.
- DevOps convention selected → preselect `dirs += ".worktrees/deploy"` and `branches += "deploy"`; remove only by explicit opt-out.
- Accept explicit project-relative `files`, recursive `dirs`, and `branches`. Strip leading `./`/`/` and trailing `/`; reject absolute paths, `..`, and nonportable globs. Strip `refs/heads/` from `branches`.
- Selected dir is git worktree (`git worktree list --porcelain`) → offer linking its checked-out branch in `branches`.
- Inspect metadata/config only. Leave protected contents untouched—never read, print, diff, stage, hash, create, or edit files inside protected dirs (including `.worktrees/deploy`).
- Merge into existing configs; keep unrelated or stricter settings. On re-run/`update`/`auto-update`, replace only `sensitive-guard.py` hook entries. Stop on incompatible policy (skip and report in `auto-update`).
- Warn if protected file is tracked or in Git history; denial does not remove history.
- Rules/prompts are not access controls.

## Layer 1: Native static mapping

Compile every manifest entry (`<name>` from `filenames`, `<file>` from `files`, `<dir>` from `dirs`):

| Agent | Targets | Rules |
|---|---|---|
| Codex | `.codex/config.toml` | Active profile (or new `project-edit` below): `glob_scan_max_depth = 6`; under `[permissions.<profile>.filesystem.":workspace_roots"]` set `"<name>" = "deny"`, `"**/<name>" = "deny"`, `"<file>" = "deny"`, `"<dir>" = "deny"`. Stop before changing legacy, `danger-full-access`, or managed postures. Applies to new sessions; needs project trust. |
| Claude Code | `.claude/settings.json` | Merge `permissions.deny`: `<name>` → `Read(<name>)`, `Grep(<name>)`, `Glob(<name>)`; `<file>` → `Read(/<file>)`, `Grep(/<file>)`, `Glob(/<file>)`; `<dir>` → `Read(/<dir>/**)`, `Grep(/<dir>/**)`, `Glob(/<dir>/**)`. |
| Cursor | `.cursorignore`, `.cursor/cli.json` | `.cursorignore`: `<name>`, `/<file>`, `/<dir>/`. `.cursor/cli.json`: keep/ensure `permissions.allow`; merge `permissions.deny`: `<name>` → `Read(<name>)`, `Read(**/<name>)`; `<file>` → `Read(<file>)`; `<dir>` → `Read(<dir>/**)`. |
| Antigravity | `.gitignore`, IDE/App | `.gitignore`: `<name>`, `/<file>`, `/<dir>/`. Require project Strict Mode and project read denial in desktop/IDE; list as external settings for confirmation. Keep global `~/.gemini/antigravity-cli/settings.json` untouched—enforce Antigravity via `.gitignore`, Strict Mode, and Layer 2 hooks. |

New `.codex/config.toml` skeleton:

```toml
default_permissions = "project-edit"

[permissions.project-edit]
extends = ":workspace"

[permissions.project-edit.filesystem]
glob_scan_max_depth = 6

[permissions.project-edit.filesystem.":workspace_roots"]
"<name>" = "deny"
"**/<name>" = "deny"
"<file>" = "deny"
"<dir>" = "deny"
```

## Layer 2: Shared hook guard

Copy `assets/hooks/sensitive-guard.py` byte-for-byte to `.agents/hooks/sensitive-guard.py` and `chmod +x`. Script locates `<main-repo>/.agents/sensitive-access.json` via `git rev-parse --git-common-dir` (fallback: worktree `.agents/sensitive-access.json` when main lacks one), fails closed on broken input/policy, blocks protected paths/globs/symlinks/patches/MCP args/shell/git branch reads and all-branch content scans (allowing metadata commands like `git branch -a`, `git log --all --oneline`), and denies all tools when `cwd` is in a protected dir or on a protected branch. Editing `.agents/sensitive-access.json` and `sensitive-guard.py` stays allowed so `setup-rules`, `update`, `auto-update`, `quick-proto`, and `quick-play` keep working.

### Project-level hooks

Merge without dropping unrelated hooks (keep Cursor `subagentStart`):

- **Claude Code** (`.claude/settings.json`, `hooks.PreToolUse`):
  ```json
  {
    "matcher": ".*",
    "hooks": [
      {
        "type": "command",
        "command": "python3 \"${CLAUDE_PROJECT_DIR}/.agents/hooks/sensitive-guard.py\" --agent claude",
        "timeout": 10
      }
    ]
  }
  ```
- **Codex** (`.codex/hooks.json`, `hooks.PreToolUse`; needs project trust):
  ```json
  {
    "matcher": ".*",
    "hooks": [
      {
        "type": "command",
        "command": "python3 .agents/hooks/sensitive-guard.py --agent codex",
        "timeout": 10
      }
    ]
  }
  ```
- **Cursor** (`.cursor/hooks.json`, under `hooks.beforeReadFile`, `hooks.beforeShellExecution`, `hooks.beforeMCPExecution`, `hooks.preToolUse`):
  ```json
  {
    "command": "python3 .agents/hooks/sensitive-guard.py --agent cursor",
    "timeout": 10,
    "failClosed": true
  }
  ```
- **Antigravity** (`.agents/hooks.json`, top-level named hook; process CWD is `.agents/`):
  ```json
  {
    "sensitive-access-guard": {
      "PreToolUse": [
        {
          "matcher": "*",
          "hooks": [
            {
              "type": "command",
              "command": "python3 ./hooks/sensitive-guard.py --agent antigravity",
              "timeout": 10
            }
          ]
        }
      ]
    }
  }
  ```

### User-global shim (worktree launch protection)

Launching an Agent inside a protected worktree (e.g. `.worktrees/deploy`) stops upward discovery at its `.git` file, where the protected branch lacks main's hooks. Global shim closes that gap across all worktrees and auto-yields (`--scope global`) when current worktree has project hook (except Codex, where global shim stays active for untrusted repos).

- Copy `assets/hooks/sensitive-guard.py` byte-for-byte to `~/.agents/hooks/sensitive-guard.py` and `chmod +x`.
- Merge `--scope global` entry running `python3 "$HOME/.agents/hooks/sensitive-guard.py" --agent <tool> --scope global` into:
  - `~/.claude/settings.json` (`hooks.PreToolUse`, matcher `.*`)
  - `~/.codex/hooks.json` (`hooks.PreToolUse`, matcher `.*`)
  - `~/.cursor/hooks.json` (`beforeReadFile`, `beforeShellExecution`, `beforeMCPExecution`, `preToolUse`, each `failClosed: true`)
  - `~/.gemini/config/hooks.json` (`sensitive-access-guard.PreToolUse`, matcher `"*"`)
- `setup-rules` / `update`: recommend shim when missing or outdated; list all `~/` targets in the confirmation manifest before writing. `auto-update`: install/refresh global shim automatically without prompting.

## Auto-update migration

Applies only when `.agents/sensitive-access.json` or legacy static denies exist in project (skip sensitive-access writes if project has neither):

1. `.agents/sensitive-access.json` exists → keep verbatim (preserves opt-outs and custom entries).
2. Missing (legacy project with existing denies in `.claude/settings.json`, `.cursorignore`, `.cursor/cli.json`, `.codex/config.toml`, or `.gitignore`) → synthesize `.agents/sensitive-access.json` from detected entries; if `CLAUDE.local.md` has `## DevOps`, also merge `dirs += ".worktrees/deploy"` and `branches += "deploy"`.
3. Refresh `.agents/hooks/sensitive-guard.py` (executable), re-merge Layer 1 and Layer 2 project configs, and install/refresh user-global shim.

## Validate and report

- Parse changed JSON/TOML; run `python3 -m py_compile` on installed `sensitive-guard.py` copies.
- Run `git check-ignore` on `filenames`, `files`, and `dirs` without reading protected contents.
- Smoke-test `sensitive-guard.py` with synthetic stdin JSON (allow + deny) without touching real secrets.
- Report limitations: Codex project trust requirement; Antigravity desktop/IDE Strict Mode external setting; background IDE indexing risk if protected worktree opened directly as standalone workspace; shared `.git/objects` and non-sandboxed subprocess bounds.
