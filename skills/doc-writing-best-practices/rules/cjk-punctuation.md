---
title: Use full-width punctuation in Chinese sentences
impact: MEDIUM
tags: cjk, typography, punctuation
---

## Use full-width punctuation in Chinese sentences

Use full-width punctuation in Chinese sentences. Full-width glyphs match CJK width with built-in spacing; half-width marks tighten line rhythm and crowd commas/periods against preceding char.

| Use | Avoid |
|---|---|
| `，` `。` `！` `？` `：` | `,` `.` `!` `?` `:` |
| `（）` `《》` | `()` `<>` |
| `、` (enumeration) | `/` |

**Incorrect (half-width colon, parentheses, commas, and period in Chinese sentence):**

```markdown
这条规则有三个前提: 已安装 Node(版本 20+), 已配置代理, 且网络可达.
```

**Correct:**

```markdown
这条规则有三个前提：已安装 Node（版本 20+）、已配置代理，且网络可达。
```

**Exceptions:** keep half-width punctuation in pure English sentences, code, file paths, commands, and inside inline code spans. Decide by **paragraph primary language**, not whole doc.
