---
title: Use tables for shared dimensions, lists otherwise
impact: LOW
impactDescription: Forced tables create sparse empty cells; bloated cells cause horizontal scrolling
tags: struct, markdown, table, list
---

## Use tables for shared dimensions, lists otherwise

One criterion: **do all items answer same set of questions?**

Yes — use table so readers compare down columns:

```markdown
| 环境 | 副本数 | 镜像 tag | 命名空间 |
|---|---|---|---|
| 预发 | 1 | latest | app-pre |
| 生产 | 3 | 版本号 | app |
```

No — use list; forcing heterogeneous items into table leaves sparse empty cells:

```markdown
- **前置条件**：已安装 Docker 与 kubectl
- **注意**：首次部署需手工创建 Secret
- **回滚**：`kubectl rollout undo deployment/app`
```

**Keep table cells to 1–2 sentences.** Long paragraphs stretch columns into horizontal scrolling; switch to list + subheadings.

**Over 5 columns: transpose or split.** Readers rarely finish horizontally scrolling tables on narrow screens.
