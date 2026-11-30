---
name: doc-style
description: "Chinese technical doc rules: copy-ready examples, rationale (why not just what), heading hierarchy, code-fence language tags, reference links, tables vs. lists, CJK spacing, and full-width punctuation. Use when writing, editing, or reviewing human-facing Chinese technical docs — READMEs, design docs, runbooks, changelogs, PR descriptions, or Markdown files. Not for English docs, agent-loaded files (SKILL.md/CLAUDE.md/AGENTS.md), or single-line commit messages."
license: MIT
metadata:
  author: JinsYin
  version: "1.0.0"
---

# Doc Style

Human-facing Chinese technical doc rules: 8 rules, 3 categories, ordered by **consequence of violation**.

Docs fail silently without compiler — check explicitly before finish. Done when every applicable rule holds in edited doc; record project exceptions in project `CLAUDE.md`.

## 1. Content Quality (HIGH)

### Copy-ready examples

Use realistic project values readers paste and run directly. Dummy placeholders (`foo` / `bar` / `<your-value-here>`) push completion onto readers — usually exact knowledge doc omitted — causing wrong copies or follow-up questions.

**Weak (generic placeholders force readers to guess paths and args):**

```bash
docker build -f <dockerfile> --build-arg <key>=<value> -t <tag> .
```

**Strong (realistic project values, paste-and-run):**

```bash
docker build -f deploy/docker/Dockerfile.backend \
  --build-arg MODULE=dap-admin \
  -t dap-admin:latest .
```

When reader must supply value (e.g. secret), use **meaningful uppercase placeholder** and state source on next line:

```bash
export NEXUS_PASSWORD=<NEXUS_PASSWORD>
# 来源：密码管理器「内网 Nexus」条目
```

**Annotate what is wrong in bad examples.** Incorrect snippet without reason makes readers memorize shape instead of cause, repeating mistake in another form.

### Explain why, not just what

State **why** alongside **what** so readers judge if instruction still applies when context shifts. Procedure-only docs leave two choices when reality differs: copy blindly or abandon.

**Weak (states flag without explaining what breaks if omitted):**

```markdown
本地构建必须加 `-P opengauss` 参数。
```

**Strong (explains default, failure mode, and why debugging is hard):**

```markdown
本地构建必须加 `-P opengauss`：父 pom 里 `gaussdb` 是 `activeByDefault=true`，
不加会把 GaussDB 驱动打进 jar，连本地 openGauss 容器时协议不兼容。
报错出现在运行期连库那一刻，与构建命令相距很远，很难反查到是 profile 的问题。
```

Always document three kinds of "why":

- **Counter-intuitive decisions** — else someone "optimizes" them away
- **Past pitfalls** — include exact error symptom for symptom search
- **Exceptions and boundaries** — state when rule does not apply

## 2. Document Structure (MEDIUM)

### Code-fence language tags

Add accurate language tag to every fenced code block. Labeling YAML as `json` worse than omitting — wrong highlighting misleads on structure. Tag terminal output, logs, and directory trees explicitly as `text` to signal intentionally unhighlighted, not forgotten.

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

### Heading hierarchy

Step headings one level at a time (`H1 → H2 → H3 → H4`), one H1 per doc (title), cap depth at H4. Skipping breaks TOC generators, anchor navigation, and retrieval chunkers; needing H5 or H6 signals section should split into own doc.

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

### Reference links

Use reference links when doc has **> 5 links** or cites same target > 1 time; keep few one-off links inline. Long inline URLs clutter source and diffs; repeated inline targets drift into dead links on edit.

In body text, use collapsed links `[文本][]` where link text is label; use full form `[文本][标签]` only when identical text points to different targets or different text shares one target:

```markdown
- 调研记录：[API 网关产品能力调研][]、[多环境隔离调研][]
- 文档链接：[Envoy Gateway Concepts][]
```

Group definitions at doc end with invisible HTML comments — local files first, external URLs second — sorted by first appearance per group:

```markdown
<!-- 文件链接（调研记录） -->
[API 网关产品能力调研]: ../research/api-gateway-product-capabilities.md
[多环境隔离调研]: ../research/api-gateway-multi-env-isolation.md

<!-- URL 链接（技术参考） -->
[Envoy Gateway Concepts]: https://gateway.envoyproxy.io/docs/concepts/
```

Verify 1-to-1 matching after edits (`markdownlint` `MD052` / `MD053`): undefined references render literally as `[文本][]`; orphaned definitions pile up silently.

### Tables vs. lists

One criterion: **do all items answer same set of questions?** Yes → table (compare down columns); No → list (avoid sparse empty cells). Keep cells to 1–2 sentences (list + subheadings for longer text); transpose or split tables over 5 columns.

**Table (shared dimensions):**

```markdown
| 环境 | 副本数 | 镜像 tag | 命名空间 |
|---|---|---|---|
| 预发 | 1 | latest | app-pre |
| 生产 | 3 | 版本号 | app |
```

**List (heterogeneous items):**

```markdown
- **前置条件**：已安装 Docker 与 kubectl
- **注意**：首次部署需手工创建 Secret
- **回滚**：`kubectl rollout undo deployment/app`
```

## 3. Chinese Typography (MEDIUM)

### CJK spacing

Separate Chinese chars from Latin letters, Arabic numerals, and inline code with half-width space.

**Incorrect (missing spaces around numerals, Latin words, and inline code):**

```markdown
迁移在2024年完成，用Kustomize管理overlay，执行`kubectl apply`即可，共28条规则，耗时3天。
```

**Correct:**

```markdown
迁移在 2024 年完成，用 Kustomize 管理 overlay，执行 `kubectl apply` 即可，共 28 条规则，耗时 3 天。
```

Exceptions and boundaries:

- **Full-width punctuation:** flush directly against Latin words or inline code — no space before `，` or `。` (`管理 overlay，`, ``执行 `kubectl apply`。``).
- **Tight pairs & ordinals:** keep number-unit pairs closed (`3ms`, `8GB`); omit space in fixed Chinese ordinals (`第3章`).
- **Inline code:** keep half-width spaces outside backticks (``共 `28` 条``).
- **Existing docs:** add spaces in new docs; when editing existing unspaced doc, stay consistent across doc rather than mixing spaced and unspaced lines.

### Chinese punctuation

Use full-width punctuation in Chinese sentences. Decide by **paragraph primary language**, not whole doc.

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

**Exceptions:** keep half-width punctuation in pure English sentences, code, file paths, commands, inside inline code spans, and fixed technical slash terms (`CI/CD`, `HTTP/2`, `read/write`).

## Relationship to project conventions

Cross-project baseline. Project glossaries, platform names, and external copy tone belong in project `CLAUDE.md`, not here. Project conventions win on conflict.
