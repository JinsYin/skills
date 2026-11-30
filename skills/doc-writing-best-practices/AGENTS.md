# Doc Writing Best Practices

> Generated from `rules/` by `scripts/build.sh`. Do not edit by hand.
> Generated at: 2026-11-30 11:04:57

## 1. Content Quality


### Make examples copy-ready without dummy placeholders

Use realistic project values readers paste and run directly. Dummy placeholders (`foo` / `bar` / `<your-value-here>`) push completion onto readers — usually exact knowledge doc omitted — causing wrong copies or follow-up questions.

**Weak (generic placeholders force reader to guess valid paths and args):**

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

**Annotate what is wrong in bad examples.** Incorrect snippet without reason makes readers memorize shape instead of cause, repeating mistake in different shape.


### Explain why, not just what

State **why** alongside **what** so readers judge whether instruction still applies when context shifts. Procedure-only docs leave two choices when reality differs: copy blindly or abandon.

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

Strong version lets readers infer whether flag still applies after switching DBs and how to diagnose build-time-causes-runtime-failure bugs.

**Three kinds of "why" always required:**

- **Counter-intuitive decisions** — else someone "optimizes" them away
- **Past pitfalls** — include exact error symptom for symptom search
- **Exceptions and boundaries** — state when rule does not apply

## 2. Document Structure


### Tag every fenced code block with its language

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


### Never skip heading levels; one H1 per doc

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


### Use reference links when links are many or targets repeat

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


### Use tables for shared dimensions, lists otherwise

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

## 3. Chinese Typography


### Add spaces between Chinese and Latin text or inline code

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


### Add spaces between Chinese text and Arabic numerals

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


### Use full-width punctuation in Chinese sentences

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

