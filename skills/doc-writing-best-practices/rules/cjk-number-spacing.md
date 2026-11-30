---
title: Add spaces between Chinese text and Arabic numerals
impact: MEDIUM
tags: cjk, typography, spacing
---

## Add spaces between Chinese text and Arabic numerals

Separate Chinese chars from Arabic numerals with half-width space. Direct contact shifts glyph density abruptly, forcing extra visual pause.

**Incorrect (Chinese chars flush against numerals):**

```markdown
迁移在2024年完成，共28条规则，耗时3天。
```

**Correct:**

```markdown
迁移在 2024 年完成，共 28 条规则，耗时 3 天。
```

**Exceptions:** keep tight number-unit pairs closed without Chinese between (`3ms`, `8GB`); omit space in fixed Chinese ordinals like `第3章`.

Same for inline code: when writing `28` as `` `28` ``, keep half-width spaces outside backticks (``共 `28` 条``).
