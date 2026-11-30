---
title: Add spaces between Chinese and Latin text or inline code
impact: LOW
tags: cjk, typography, spacing
---

## Add spaces between Chinese and Latin text or inline code

Separate Chinese chars from Latin letters and inline code with half-width space. Most visible on inline code — backticks render as shaded pills that look cramped flush against Chinese text.

**Incorrect (missing spaces around Latin words and inline code):**

```markdown
用Kustomize管理overlay，执行`kubectl apply`即可。
```

**Correct:**

```markdown
用 Kustomize 管理 overlay，执行 `kubectl apply` 即可。
```

**Flush full-width punctuation directly against Latin words or inline code:** Chinese punctuation carries built-in whitespace; leave no space before `，` or `。` (e.g. `管理 overlay，` or ``执行 `kubectl apply`。``).

Impact is LOW (comprehension unaffected), but mixing spaced and unspaced text in one doc looks sloppier than matching existing style — add spaces in new docs, stay consistent across edited docs.
