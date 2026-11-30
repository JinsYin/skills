---
title: Tag every fenced code block with its language
impact: MEDIUM
impactDescription: Untagged blocks lose syntax highlighting, sharply reducing readability on long snippets
tags: struct, markdown, code-block
---

## Tag every fenced code block with its language

Add accurate language tag to every fenced code block. Untagged blocks lose highlighting, turning long configs or code into gray wall for cost of few chars.

**Incorrect (missing language tag — renders without highlighting):**

````markdown
```
FROM node:24-alpine
RUN corepack enable
```
````

**Correct (`dockerfile` tag):**

````markdown
```dockerfile
FROM node:24-alpine
RUN corepack enable
```
````

Common tags: `bash`, `java`, `tsx`, `ts`, `sql`, `yaml`, `dockerfile`, `json`, `markdown`, `diff`.

**Tag accurately:** labeling YAML as `json` worse than omitting — wrong highlighting misleads on structure.

**Use `text` for plain output:** tag terminal output, logs, directory trees as `text` to signal intentionally unhighlighted, not forgotten.
