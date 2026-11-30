---
title: Use reference links when links are many or targets repeat
impact: MEDIUM
impactDescription: Long inline URLs clutter source and repeated inline targets drift into dead links on edits
tags: struct, markdown, link
---

## Use reference links when links are many or targets repeat

Criterion: **use reference links when doc has > ~5 links or cites same target > 1 time**; keep few one-off links inline. Long inline URLs wrap list items across lines (hurting source readability and diff review); repeated inline targets easily leave dead links on update.

**In body text**, use collapsed links `[文本][]` where link text is label; use full form `[文本][标签]` only when identical text points to different targets or different text shares one target:

```markdown
- 调研记录：[API 网关产品能力调研][]、[多环境隔离调研][]
- 文档链接：[Envoy Gateway Concepts][]
```

**Group definitions at doc end** with invisible HTML comments: local files first, external URLs second; sort by first appearance per group for cross-checking:

```markdown
<!-- 文件链接（调研记录） -->
[API 网关产品能力调研]: ../research/api-gateway-product-capabilities.md
[多环境隔离调研]: ../research/api-gateway-multi-env-isolation.md

<!-- URL 链接（技术参考） -->
[Envoy Gateway Concepts]: https://gateway.envoyproxy.io/docs/concepts/
```

**Verify 1-to-1 matching after edits** (`markdownlint` rules `MD052` / `MD053`): undefined references render literally as `[文本][]`; orphaned definitions after deleting body text pile up silently.
