---
title: Never skip heading levels; one H1 per doc
impact: MEDIUM
impactDescription: Skipped levels corrupt generated tables of contents and section hierarchy
tags: struct, markdown, heading
---

## Never skip heading levels; one H1 per doc

Step headings one level at a time (`H1 → H2 → H3 → H4`), use single H1 as doc title, cap depth at H4. Jumping H1 → H3 breaks TOC generators, anchor navigation, and retrieval chunkers — they infer parent-child hierarchy from heading levels and misparent skipped headings.

**Incorrect (skips H2 between H1 and H3):**

```markdown
# 部署指南

### 前置条件      ← 跳过了 H2

## 步骤
```

**Correct:**

```markdown
# 部署指南

## 前置条件

## 步骤

### 步骤一：构建镜像
```

One H1 per doc (title); multiple H1s as dividers make one doc read like stitched files.

**Cap depth at H4.** Needing H5 or H6 signals section should split into own doc — by level four, readers lose surrounding context.
