# Agent Conventions

## Core

### General

- Reply in Chinese; keep AI terms untranslated.
- Ask before deleting or overwriting active edits; reference external dirs only when told.
- `skills-lock.json` owns installed skills; if present and `.agents/skills/` missing, restore first via `npx skillsw@latest install --clean`.

### Git & Logs

- Commit session changes only: scoped Conventional Commits with Chinese descriptions, no `Co-authored-by`.
- Keep history linear (fast-forward merge, else `rebase`); avoid `git reset --hard`.
- Log notable changes in Chinese under `[Unreleased]` in root `CHANGELOG.md` in `Keep a Changelog` format; cut versions only via `/version-release`.
- Log to root `PROMPTS.md` (`# PROMPTS`, `| Time | Prompt |`, `YYYY-MM-DD HH:mm`) only user-invoked skills/commands (e.g. `/cmd`, `$skill`) or confirmed command suggestions (reconstruct as `/cmd ...`; skip plain chat): distill prompt + in-run answers to concise intent and key choices (`<br>` if multi-line), and commit with docs/changelog or task changes (never `--amend`).

# Antigravity Conventions

## Conversation rules

- Do not use non-text drawing methods during conversations.
- In conversations, refer to project files using plain-text paths, not clickable links; use relative paths when filenames conflict.
- Always call `ask_question` to ask, interview, or confirm with user (including yes/no); never ask questions in plain-text replies.
