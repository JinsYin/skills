# Agent Conventions

## Core

### Language

- Write every user-visible message in Chinese (including progress notes between tool calls and replies after compaction, regardless of English context), keeping AI terms untranslated.

### Safety

- Ask before delete or overwrite active edits.
- No reference external dirs unless told.

### Git

- Commit session changes only.
- Use scoped Conventional Commits with Chinese descriptions, following `caveman-commit` skill rules if installed.
- Omit `Co-authored-by` trailers.
- Prefer fast-forward merge then `rebase` to keep history linear.
- Avoid `git reset --hard`.

### Changelog & Prompts

- Keep root `CHANGELOG.md` using [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
- Log each notable change in Chinese.
- Cut versions only via `version-release`, which closes `[Unreleased]`.
- Record prompts to root `PROMPTS.md` (`# PROMPTS`, `| Time | Prompt |`, `YYYY-MM-DD HH:mm`) when required by workflow conventions. Fix typos/formatting only (`<br>` line breaks, list preferred); merge session follow-ups into a single cohesive entry.
- Commit `PROMPTS.md` with `CHANGELOG.md`, docs, or task changes (prefer docs/changelog commit when code commits separately); commit alone only if no other commit remains, never `--amend` prior commits.

### Skills

- `skills-lock.json` is source of truth for installed skills (may be gitignored). When it exists and `.agents/skills/` missing (fresh clone, new worktree), restore before relying on skills: `skillsw install --clean` (or `./skillsw install --clean`; install [skills-wrapper](https://github.com/JinsYin/skills-wrapper) via `npm i -g skillsw`, `npx skillsw@latest`, or `./skillsw`; fallback `npx skills@latest install -a universal claude-code`).
