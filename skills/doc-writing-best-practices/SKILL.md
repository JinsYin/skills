---
name: doc-writing-best-practices
description: "Chinese technical doc rules: copy-ready examples, rationale (why not just what), heading hierarchy, code-fence language tags, reference links, tables vs. lists, CJK-Latin/number spacing, and full-width punctuation. Use when writing, editing, reviewing, or tidying human-facing Chinese technical docs — READMEs, design docs, runbooks, changelogs, Markdown files, doc comments, or commit descriptions."
license: MIT
metadata:
  author: JinsYin
  version: "1.0.0"
---

# Doc Writing Best Practices

Chinese technical doc rules: 9 rules, 3 categories, ordered by **consequence of violation**.

## How to use this skill

Small ruleset: match task in routing table or index, read matching `rules/<id>.md`. Batch doc tidy: reading full `AGENTS.md` is cheap.

| What you are doing | Read first |
|---|---|
| Write any Chinese doc | `cjk-*` (3 rules — lowest cost, immediate payoff) |
| Write README / design doc | `content-*`, `struct-heading-no-skip`; add `struct-reference-links` if > 5 links or repeated targets |
| Write runbook / procedure | `content-example-copy-ready`, `struct-code-fence-language` |
| Tidy existing docs | All (`AGENTS.md`) |

Docs fail silently without compiler — check explicitly before finish. Done when every applicable rule holds in edited doc; record project exceptions in project `CLAUDE.md`.

## Categories and impact

Ordered by consequence of violation, not frequency (`cjk-*` applies most often, lightest consequence):

| Priority | Category | Impact | Prefix | Rules |
|---|---|---|---|---|
| 1 | Content quality | HIGH | `content-` | 2 |
| 2 | Document structure | MEDIUM | `struct-` | 4 |
| 3 | Chinese typography | MEDIUM | `cjk-` | 3 |

## Rule index

### 1. Content quality (HIGH)

- `content-example-copy-ready` — Realistic, paste-and-run values; placeholders get copied wrong in reader environment
- `content-why-not-just-what` — State why alongside what so readers judge if rule still applies when context shifts

### 2. Document structure (MEDIUM)

- `struct-code-fence-language` — Tag every fenced code block with language; wrong tags mislead worse than none; plain output uses `text`
- `struct-heading-no-skip` — Step headings one level at a time, one H1 per doc, cap depth at H4
- `struct-reference-links` — Use reference links when doc has > ~5 links or repeated targets; group definitions at end
- `struct-table-vs-list` — Tables for shared dimensions, lists otherwise; keep table cells to 1–2 sentences

### 3. Chinese typography (MEDIUM)

- `cjk-latin-spacing` — Half-width space between Chinese text and Latin letters or inline code; stay consistent across doc
- `cjk-number-spacing` — Half-width space between Chinese text and Arabic numerals
- `cjk-punctuation` — Full-width punctuation in Chinese sentences; decide by paragraph primary language, not whole doc

## Relationship to project conventions

Cross-project baseline. Project glossaries, platform names, and external copy tone belong in project `CLAUDE.md`, not here. Project conventions win on conflict.

## Full compiled version & maintenance

Read `AGENTS.md` when full ruleset needed at once. Generated from `rules/` by `scripts/build.sh` — **never edit by hand**. Rebuild after editing `rules/`:

```bash
bash scripts/build.sh
```
