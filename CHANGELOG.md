# Changelog

本文件记录项目的所有重要变更。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- **`devops-best-practices` `direct-deploy` 补充可配置 `INGRESS_HOST` 与部署期资源 Patch 约定**：`skills/devops-best-practices/references/direct-deploy.md` 在 `deploy.env.example` 模板与 `ci-deploy.sh` 拆分步骤中明确不进入 ConfigMap/Secret 的部署期资源 Patch 区块（`INGRESS_HOST=CHANGE_ME`、可选 `SERVER_HOST_ALIASES=`），在域名未固化于仓库时要求 Kustomize overlay 与 Helm `values-<env>.yaml` 保持 `host: CHANGE_ME` 并由 `ci-deploy.sh` 校验 RFC 1123 / `*.domain` 通配域名（支持留空回退公共地址主机名）后通过 JSON 6902 Patch 覆写 `/spec/rules/0/host`（#123）。

- **`addyspec` 新增 `/addyspec design-to-code` 子命令并在全流程中引导使用**：`skills/addyspec/SKILL.md` 的 `description` 与 `Dispatch` 表新增 `design-to-code` 本地子命令（透传 `$ARGUMENTS` 调用 `/design-to-code`），Step 2/3 针对 `disable-model-invocation: true` 技能改为检查已安装技能目录并读取 `SKILL.md`（缺失时提示 `npx skills add jinsyin/skills --skill design-to-code`）；`Supplements` 新增 `design-to-code` 前置校验（兼容 `restyle`）与 0→1 交接规则，并在 `spec`、`plan`（含 `build auto` Step 3 拦截 0→1 独立 UI 还原 spec）与 `build` Stage 1 统一引导使用 `/addyspec design-to-code`；同步更新 `skills/setup-rules/assets/conventions/sdd/addy.md` 将 Addy 约定中的 `/design-to-code` 引导改为 `/addyspec design-to-code`。

- **setup-rules 自动在根 `AGENTS.md` 顶部托管多端 rules 优先遵守与回退读取规则**：`catalog.json` 为 4 个基础 Agent 适配器补充 `agent_name` 与目录级 `rules_pointer`（Claude Code → `.claude/rules/`、Codex → `.codex/config.toml` (`developer_instructions`)、Cursor → `.cursor/rules/`、Antigravity → `.agent/rules/`）；`setup_rules.py` 在 `setup-rules`、`update`、`auto-update`、`prototype`/`showcase` 工作树预设及遗留根文档迁移中自动在 `AGENTS.md` 的 `# Project Conventions` 正下方注入并按已启用基础适配器动态同步首条 `MUST` 规则（要求首先遵守当前活跃 Agent 的 rules，且若上下文尚未注入则在行动前先读取对应路径），同时保留用户自定义正文与章节并在 `inspect` 中纳入 `AGENTS.md` drift 检测。

- **Skill Workflow 新增三端低阶交付 `skill-shipper` subagent 与 `write-great-skill` 轻量档位衔接**：新增 `.claude/agents/skill-shipper.md`（`sonnet` / `medium`）、`.codex/agents/skill-shipper.toml`（`skill_shipper`，`gpt-6.1-terra` / `medium`）与 `.agent/agents/skill-shipper.md`（`flash` 档位映射 Gemini 4 Hydrogen），并在根 `AGENTS.md` 的 `## Skill Workflow` 指定 Ship + Sync 统一委派对应低阶 subagent；`write-great-skill` Step 5 同步补充跨端中立衔接（优先委派项目 shipper 或低阶 `medium` effort subagent，且项目模型策略优先），避免交付阶段默认 `inherit` 主会话高阶模型。

- **setup-rules 新增 `quick-proto` 与 `quick-play` 工作树快捷指令及技能隔离**：`catalog.json` 新增 `workspace` 分组约定 `proto.md`（由原 `assets/templates/proto/AGENTS.md` 升级至工作树根级规范，同时保留根 `CHANGELOG.md` 与 `products/prototype/CHANGELOG.md` 并清理旧 `products/` 局部 `AGENTS.md`）与 `play.md`（零重流程直出可运行演示、自包含真实感中文 Mock、自由 UI 迭代、豁免根日志与 `play` 分支隔离），分别与 `Core` + `Vibe Coding` 组成 `quick-proto` / `quick-play` 预设；`setup_rules.py` 新增 `quick-inspect`、`quick-plan`（零落盘临时快照预演）与 `quick-apply`（支持原地/复用/挂载已有分支，新建分支时交互选择 `--orphan` 或当前 `HEAD` 基线，继承主仓适配器与默认敏感守卫并在目标分支仅提交受管规范文件），主仓 `auto-update` 自动级联刷新已初始化的 `proto` / `play` 工作树；保持主仓 `.worktreeinclude` 原样服务其他 worktree，同时通过原生 `git worktree add` 绕过复制、目标工作树创建 `.claude/skills/` 阻断 Claude Code 主仓回退穿透、升级 `.cursor/worktrees.json` 排除 `proto|play` 及清理无本地 `skills-lock.json` 的误拷 `.agents/skills/` 实现双向技能隔离；`sensitive-guard.py` 补充主仓未初始化时回退读取当前工作树策略文件，`design.md` 同步改为引导 `setup-rules quick-proto`。

- **setup-rules Antigravity 适配器交互式提问规则**：`gemini.md` 的 `Conversation rules` 新增规则，要求向用户提问、采访或确认（含是非确认）时始终调用 `ask_question` 工具，禁止在纯文本回复中直接发问。

- **nestjs-best-practices HTTP 启动安全加固基线**：新增规则 `stack-http-hardening`（`HIGH`），规定在共享 HTTP 启动函数中禁用 Express `x-powered-by`、挂载零新增依赖的轻量 API 安全响应头中间件（允许 OAuth/SSO 跳转覆写 `Referrer-Policy: no-referrer`、仅在登出接口输出 `Clear-Site-Data`），并收紧 Node `http.Server` 慢速超时满足 `keepAliveTimeout < headersTimeout <= requestTimeout` 且同步将 `connectionsCheckingInterval` 压低至 `< headersTimeout`（`requestTimeout` 仅约束入站请求、不中断流式下载）；`stack-bootstrap`、`SKILL.md`（54 → 55 条）同步更新并重建 `AGENTS.md`（#73）。

- **devops-best-practices 安全加固基线与上线前安全扫描整改 Playbook**：新增规则 `image-nginx-http-hardening`（`CRITICAL`），覆盖前端容器 `nginx.conf` 防慢速攻击超时与 `keepalive_time` 硬上限、`server_tokens off`、适配 SPA 预览与样式的安全响应头基线（含严禁在 `/` 下发 `Clear-Site-Data`），以及子 `location` 声明 `Cache-Control` 吞掉 `server` 级 `add_header` 的静默陷阱；`deploy-ingress-nginx` 补充防慢速标准注解（`limit-connections` / `proxy-connect-timeout` / `proxy-send-timeout`）、Controller `ConfigMap` 与 `configuration-snippet` 禁用边界及上游云 LB 终结说明；新增第 4 个 Playbook `references/security-scan.md`（整合移除原独立 `security-scan-remediation` Skill），覆盖报告非零计数与 `git ls-files` 范围污染核验（`git archive` 纯净重扫包）、生产依赖审计 SCA 与窄范围 override、全链路 5 层归因与边界访谈、跨层联动安全加固（交叉引用前端 Nginx / Ingress / 后端规则去重）及单源运维移交手册（含双端 Python 慢速探针、`curl -sI` 检查、CCE ConfigMap 补丁、云 LB 移交清单与扫描异议）；同步更新 `SKILL.md`、`README.md` 并重建 `AGENTS.md`（#74）。

### Changed

- **`self-improve` Step 2 按 `source` 查询 `skills-lock.json` 匹配键名而非整读锁文件**：`skills/self-improve/SKILL.md` Step 2 补充仅查询匹配键名的指引，避免在含数十个第三方技能条目的项目中整读 `skills-lock.json` 引发 `BIG-RESULT` 上下文膨胀或超长输出中间截断漏判（#126）。

- **`design-to-code` Re-entry 改为先基于 `progress.md` 源提交查 `git diff` 定向读取**：`skills/design-to-code/SKILL.md` 在 Step 2 `.design-to-code/progress.md` 补充 `source commit` 记录，并在 `### Re-entry on a wired app` 明确先运行 `git diff`（`proto` worktree 下为 `git -C .worktrees/proto diff`）仅读取变更 hunk 或目标行号范围，避免增量还原时整文件读取几十 KB 未改动的 `DESIGN.md` 与原型源码（#106）。

- **setup-rules Core `PROMPTS.md` 约定改为直接末尾追加或仅读尾部**：`skills/setup-rules/assets/conventions/core.md` 将 `Log to root PROMPTS.md` 调整为 `Append to root PROMPTS.md` 并补充 `append directly or read tail only to avoid loading history`，避免长会话收口从第 1 行整读不断增长的历史提示词表触发 `BIG-RESULT` 上下文膨胀（#105）。

- **`addyspec` 约束只读审阅与角色子代理内联目标 diff 并限定审阅范围**：`skills/addyspec/SKILL.md` 的 `Adapter` 新增条目，在委派内置只读审阅或角色子代理（含 `doubt-driven-development` 对抗复核代理）时直接内联目标 diff 或代码片段并将审阅限定在所提供范围内，避免缺少 shell `git diff` 能力的只读代理遍历全仓无关文件引发 `HEAVY-AGENT` Token 与耗时膨胀（#102）。

- **`addyspec` `debug` 排查根因后交由 `/addyspec quick` 修复**：`skills/addyspec/SKILL.md` 的 `Dispatch` 表为 `debug` 补充 `incremental-implementation` 依赖与交接说明，`Supplements` 明确 `debugging-and-error-recovery` 仅用于复现与根因定位、修复统一经 `/addyspec quick`（`references/quick.md`）落盘 `tasks/quick/`；保留根因与修复选项确认门禁（明确要求直接修复时跳过确认），只排查/无需改代码时汇报后停止、架构或多模块大改造时提示改走 `/addyspec spec` + `/addyspec plan`，其余情况在当前会话直接执行 `references/quick.md` 并将根因、确认方案、影响范围与验证项写入 `plan.md`（跳过已确认项重复访谈）。

- **`addyspec` `build auto` 自动批准计划并直接实施**：`SKILL.md` 明确 `Supplements` 在冲突时优先于上游命令文本，更新 `Dispatch` 表 `build` 说明并在 `Supplements` 规定调用 `/addyspec build`（含 `auto`/`all`）即视为批准计划——`build auto`/`all` 不再在 Step 4（或 Step 3 新生成计划后的确认环节）停下等待计划确认，若 `tasks/plan.md` 状态尚未批准（非 `Approved`/`In Progress`/`Completed`）则自动更新为 `Approved`，将未提交的 `tasks/plan.md`（及新建或未提交的 `tasks/todo.md`）作为单独前置提交后直接进入 Step 5 执行，同时保留 Steps 1–3 与 Step 6 的既有停下条件。

- **setup-rules 遗留迁移支持检测并删除项目根目录 `skillsw`**：`setup_rules.py` 将项目根目录 `./skillsw` 纳入遗留文件迁移检测（校验内容签名识别历史 `setup-rules` 分发脚本及 `skills-wrapper` 包装脚本，跳过符号链接）；在 `setup-rules`、`update`、`auto-update` 及 `prototype`/`showcase` 工作树预设中自动计划删除已识别脚本（交互模式于 `plan` 清单展示删除并待确认，工作树 `quick-plan` 同步预演并由 `quick-apply` 自动提交删除），若内容无法识别则报错或跳过并提示手动处理或通过 `remove_paths` 显式移除；`SKILL.md` 同步补充 `skillsw` 清理与冲突跳过说明。

- **将 `npx skillsw@latest` 统一改为 `npx -y github:jinsyin/skillsw`**：由于 `skillsw` 未发布至 npmjs.com，根 `AGENTS.md`、`self-improve`（`SKILL.md`）与 `setup-rules`（`SKILL.md`、`assets/conventions/core.md`）中的 `npx skillsw@latest` 统一替换为 `npx -y github:jinsyin/skillsw`。

- **Addy 约定与 `addyspec` 约定 `spec`/`plan` 同会话边界及 `Source spec` 记录**：`setup-rules` 的 `addy.md` 与 `addyspec/SKILL.md` 的 `Supplements` 同步规定独立 `/addyspec spec` 与 `/addyspec plan` 在同一会话执行（跳过 `plan` 时除外）、`/addyspec build` 建议新开会话，并在 `tasks/plan.md` 顶部记录 `Source spec: <path>`。

- **setup-rules 合并重构 `prototype.md` 与 `showcase.md` 并调整快捷子命令与 `vibecoding` 分组**：合并原 `design.md` 与 `proto.md` 为单一 `assets/conventions/prototype.md`（`## Prototype`，去重 `products/{prototype,design,fspec}` 工作树边界与衔接规则），原 `play.md` 改名为 `assets/conventions/showcase.md`（`## Showcase`），移除独立 `vibecoding.md` 并将其每轮对话改动单独提交规则直接融入 `prototype.md`（限定 `proto` 分支/原型迭代）与 `showcase.md`；`catalog.json` 将原 `workspace` 分组重命名为 `vibecoding` 分组（收纳 `Prototype` 与 `Showcase`，常规 `setup-rules` 采访同步展示），两个工作树快捷子命令由 `quick-proto` / `quick-play` 简化为 `setup-rules prototype` / `setup-rules showcase`（底层分支与目录保持 `proto` / `.worktrees/proto` 与 `play` / `.worktrees/play` 不变）；`setup_rules.py` 支持 `update` / `auto-update` 自动将存量 `## Design` / `## Proto` / `## Play` 映射升级为新约定并剔除旧 `## Vibe Coding` 标题，同时按分支与工作树路径识别技能隔离以避免主仓安装 `Prototype` 时误阻断 `.worktreeinclude` 同步；`addy.md`、`matt.md`、`addyspec` 与 `write-fspec` 中的 `Design` 约定引用同步更新为 `Prototype`。

- **setup-rules Antigravity 适配器改为 `.agent/rules/` 双文件拆分输出**：Antigravity 规则由合并写入 `.agent/GEMINI.md` 改为拆分写入 `.agent/rules/conventions.md`（组装 `# Agent Conventions`）与 `.agent/rules/antigravity.md`（`# Antigravity Conventions`，原 `assets/adapters/antigravity/gemini.md` 迁移至 `assets/adapters/antigravity/rules/antigravity.md`），两文件均声明 `trigger: always_on` frontmatter；`setup_rules.py` 支持自动识别存量 `.agent/GEMINI.md`、保留自定义 H2 段落迁移至 `.agent/rules/` 并清理旧文件与空目录（遇到非受管自定义内容则报错跳过）。

- **setup-rules 约定规则按 4 个 Agent 拆分输出，根目录仅保留单一 `AGENTS.md`**：`catalog.json` 将 `adapters` 重构为 4 个基础 Agent 适配器（`claude` → `.claude/rules/conventions.md`、`codex` → `.codex/config.toml` 顶层 `developer_instructions`、`cursor` → `.cursor/rules/conventions.mdc`、`antigravity` → `.agent/GEMINI.md` 合并 `# Agent Conventions` 与 `# Antigravity Conventions`）及 2 个在勾选 `cursor` 后于 Round 2 追问的可选增强项（`cursor_general_purpose`、`cursor_model_policy`）；项目根目录新装仅初始化单一 `AGENTS.md`（`# Project Conventions`），不再生成 `CLAUDE.local.md`、`CLAUDE.md` 与根 `GEMINI.md`；`setup_rules.py` 支持多行安全 TOML `developer_instructions` 无损合并/剥离、跨格式 H2 解析与自定义段落保留（自动剔除 frontmatter 与 `# Antigravity Conventions` 防止跨端串染），并在 `update` / `auto-update` 中自动将存量 `CLAUDE.local.md` 迁移至全部 4 个基础 Agent、将 `CLAUDE.md` 覆盖 `@CLAUDE*` 引用桩提升为根 `AGENTS.md`（若与非桩自定义 `AGENTS.md` 内容冲突则保留不覆盖）、收窄 `.gitignore` 中历史整目录 `.agent/` 为 `/.agent/skills/` 并清理旧根文件；`self-improve` 与 `write-great-skill` 同步更新规则文件引用。

- **setup-rules 合并精炼 Core 约定并重构 `PROMPTS.md` 记录规则**：`core.md` 由原 5 个子标题收拢为 `### General` 与 `### Git & Logs` 两大块并移除全部外链，技能恢复指令直接统一为 `npx skillsw@latest install --clean`（`SKILL.md` 同步更新引用），提交规范去除 `caveman-commit` 提示并将版本发布入口写明为 `/version-release`（`Keep a Changelog` 格式）；`PROMPTS.md` 改为仅记录用户显式调用的 Skill 或 Command 以及确认执行的建议命令（还原为 `/cmd ...`，跳过普通对话），并将提示词与同轮问答提炼为精简意图与关键决策，解决原 `Fix typos/formatting only` 导致大段原文堆砌与普通对话误记的问题。

- **setup-rules `PROMPTS.md` 记录改为 Core 统一强制**：`core.md` 去掉 `When workflow requires` 前提，所有项目均按 Core 记录 `PROMPTS.md`；`gsd.md`、`matt.md`、`addy.md`、`superpowers.md` 删除按 `skills-lock.json` 来源与提交时机触发记录的条目，`play.md` 不再豁免 `PROMPTS.md`（仍豁免根 `CHANGELOG.md`），`catalog.json` 中 GSD 摘要同步移除 `PROMPTS tracking`，避免 `jinsyin/skills` 来源的被动加载技能触发误记。

- **更新已安装 skills**：通过原生 `skills` CLI 更新 `caveman-compress`，刷新 `skill-creator` 的安装与内容哈希，并为安装清单补齐上游 commit；其余 8 个 skill 已是最新。

- **Addy 约定与 `addyspec` 区分 0→1 与 1→2 的 `design-to-code` 流程**：`setup-rules` 的 `addy.md` 去掉过时的 `/design-to-code <spec.md>` 参数，明确 0→1 带 UI 在骨架与基础设施后单独执行 `/addyspec spec` 并直接跑 `/design-to-code`（跳过 `plan` / `build`），1→2 新增页面或 `DESIGN.md` 未覆盖的新视觉则跑 `/addyspec spec` 与 `/addyspec plan` 并将 `/design-to-code` 置为 Stage 1、在 `/addyspec build` 执行 Stage 1 时按 `design-to-code` 流程落地（跳过 TDD）后继续后续 stage（两者均以按 `Design` 规范备妥原型与 `DESIGN.md` 为前置），同时补充 0→1 后续功能计划及 1→2 Stage 2+ 的 Visual Freeze（`scripts/visual-freeze.sh`）约束；`addyspec/SKILL.md` 的 `Supplements` 同步为 `plan` 与 `build` 增加对应规则提醒。

- **统一 `design` / 原型 / `fspec` 至 `proto` 分支与 `.worktrees/proto/products/`**：
  - `setup-rules`：`design.md` 与 `assets/templates/proto/AGENTS.md`（标题更新为 `# Product Design Conventions`）规定 `products/prototype/`、`products/design/`、`products/fspec/` 统一仅保存在 `proto` 分支（`.worktrees/proto/`），取消向 `master` 导出 `DESIGN.md` 与 `fspec`；`proto_template.target` 由 `.worktrees/proto/products/prototype/AGENTS.md` 迁移至 `.worktrees/proto/products/AGENTS.md`，`setup_rules.py` 新增旧路径 `legacy_target` 检测与清理建议/警告；`matt.md` 同步改为引用 `.worktrees/proto/products/prototype/` 及 `proto` 分支 `products/fspec/` locator。
  - `write-fspec`、`re-spec`、`design-to-code`、`backfill-prototype`：统一通过 `<products>`（存在 `.worktrees/proto/` 时解析为 `.worktrees/proto/products`，否则回退 `products`）读写设计输入；跨 worktree 的 Git 历史查询、迁移与 `restyle` 的 `DESIGN.md` 提交明确通过 `git -C .worktrees/proto` 在 `proto` 分支执行；`re-spec` 写入 feature spec 与修订记录的引用统一标明 `proto 分支 products/fspec/...`。

- **addyspec 无子命令透传 `using-agent-skills`**：`SKILL.md` 将 `argument-hint` 调整为 `[command] [args]` 并更新 `description`、引言与 `Dispatch` 分发逻辑——空参数（裸调 `/addyspec`）或自然语言提示（多词或含非 ASCII 文本）原样透传参数调用 `using-agent-skills`（同样前置校验已安装）；仅当整个输入为表中未定义的单个 ASCII token（如 `bluid`、`help`）时打印命令表并让用户选择。

- **addyspec `debug` 修复前先确认方案**：`SKILL.md` 的 `Dispatch` 第 4 步恢复 `local` 行遵循 `Supplements` 并将 `Supplements` 范围扩展至全部命令，新增 `debug` 补充规则——先汇报根因与修复选项，除非用户明确要求直接修复，否则等待确认后再修改文件或提交。

- **addyspec `fast` 范围检查先按路径/grep 止损**：收紧 `skills/addyspec/references/fast.md` 第 2 步，要求先仅凭 grep 与路径评估受影响文件数、在通过护栏前推迟整文件读取与其他 skill 加载，并在超护栏时立即停止建议升级 `/addyspec quick`、`Within guardrails` 分支再检查目标文件 `git status --short`，避免超范围升级回合重复膨胀为高 Token 探索。

### Removed

- **移除项目根目录 `skillsw` 包装脚本**：删除根目录 `./skillsw`，根 `AGENTS.md` 与 `self-improve` 统一改用 `npx skillsw@latest`。

### Fixed

- **setup-rules GSD 约定补充直调 `/gsd-*` 时优先解析项目本地 `gsd-core` 目录**：`skills/setup-rules/assets/conventions/sdd/gsd.md` 新增本地 `.agents/gsd-core/` 或 `.claude/gsd-core/` 优先于 `~/.claude/gsd-core/` 的解析规则，覆盖用户绕过 `gsdspec` 直调第三方 `/gsd-*` 技能（`gsdspec/SKILL.md` 未加载）的场景，消除本地安装仓库首轮 `file does not exist` 重试与目录探测回合（#125）。
- **devops-best-practices 规范 `.drone.yml` 块级 YAML 写法并禁止 `Dockerfile` 本地公网源回退**：`rules/ci-drone-annotated-steps.md` 新增 `.drone.yml` 统一使用多行块级 YAML（避免行内 `{}`/`[]` 折叠写法）要求，同步将 `rules/ci-drone-dag-parallelism.md`、`rules/ci-explicit-event-scope.md`、`references/delivery.md` 与 `references/direct-deploy.md` 示例及骨架中的行内流式语法统一改为块级写法；`rules/image-layer-cache-manifest-first.md` 补充遇镜像源 404 时必须在锁文件锁定镜像源已有版本、禁止在 `Dockerfile` 添加仅限本地的公网源（如 `registry.npmjs.org`）回退以免掩盖内网隔离 CI 构建失败；同步更新 `SKILL.md` 索引并重建 `AGENTS.md`（#120）。
- **nestjs-best-practices `db-gauss-driver-selection` 补充锁定 `gaussdb-nodejs-protocol@0.2.3`**：在 `rules/db-gauss-driver-selection.md` 的声明表与根 `pnpm.overrides` 示例中新增 `"gaussdb-nodejs-protocol": "0.2.3"`，防止 `gaussdb-nodejs@0.2.3` 凭 `^0.2.3` 漂移至未同步到 `npmmirror`/内网镜像源的 `0.2.4`（仅增 `0.2.3` 未使用的 SM3 鉴权）导致内网 CI 构建 404（含共享可选 `pg` peer 快照的同仓 `drizzle-orm` 应用），并重建 `skills/nestjs-best-practices/AGENTS.md`（#119）。
- **addyspec `Supplements` 视觉冻结脚本路径改为 `<app>/scripts/visual-freeze.sh` 适配 monorepo**：将 `skills/addyspec/SKILL.md` 的 `design-to-code` 与 `plan` 两处 `scripts/visual-freeze.sh` 改为 `<app>/scripts/visual-freeze.sh`（首次出现注明 `<app>` 为仓库根或 monorepo 前端目录），与 `design-to-code` 及 `setup-rules` 保持一致（#116）。
- **setup-rules 视觉冻结脚本路径改为 `<app>/scripts/visual-freeze.sh` 适配 monorepo**：将 `skills/setup-rules/assets/conventions/prototype.md` 及 `sdd/{addy,matt,superpowers}.md` 共 5 处裸路径 `scripts/visual-freeze.sh` 统一改为 `<app>/scripts/visual-freeze.sh`（在 `prototype.md` 注明 `<app>` 为仓库根或 monorepo 前端目录），与 `design-to-code` 目录约定对齐，消除 monorepo 下误探测根路径报错（#115）。
- **gsdspec 补充 Antigravity 运行时适配并统一 plan-phase Context7 主上下文核证口径**：`SKILL.md` 将 `## Codex adapter` 扩展为 `## Runtime adapters (Codex / Antigravity)`，明确 Antigravity 下走 `.agents/skills/gsd-<name>/SKILL.md`（或 `.claude/skills/gsd-<name>/SKILL.md`）并优先解析项目本地 `.agents/gsd-core/` 或 `.claude/gsd-core/`（覆盖上游硬编码 `@~/.claude/gsd-core/...` 避免读文件报错），同时映射 `ask_question` / `invoke_subagent`；`references/plan.md` `--plan-phase` Step 1 改为遵循 `common.md` §D 在主上下文先完成外部技术文档核证再传入研究阶段，消除与 §D「禁止经子 Agent 查 Context7」的内部矛盾（#112）。
- **spring-boot-best-practices 补充 GaussDB Distributed GSI 运行期 DML 限制**：`rules/db-distributed-unique-index.md` 补充非分布列 `UNIQUE`（含新建表内联约束与显式 GSI）在分布式 GaussDB 下禁止 `UPDATE` 修改 GSI 分布键列且含 GSI 表拒绝 `SELECT ... FOR UPDATE` / `UPSERT` / `MERGE INTO` / `IUD RETURNING` 的约束，明确非 GSI 列走精确 `lambdaUpdate().set(...)`、变更 GSI 列走同事务保留 `id`/`createdAt` 的 `DELETE + INSERT`（捕获 `DuplicateKeyException` 重抛 unchecked 业务异常回滚）并用普通 `selectById` 替代 `FOR UPDATE`；同步微调 `SKILL.md` 索引并重建 `AGENTS.md`（#111）。
- **self-improve agy 适配器识别 `$skill` 手动调用语法**：`scripts/runtimes/agy.py` 在 `events()` 处理用户输入（`st == USER`）时新增小写开头技能名匹配正则 `MANUAL`，与原有 `/` 斜杠命令合并去重，修复 Antigravity 中 `$gsdspec` 等手动调用在 digest 中被误标为 `auto` 的问题，并避免误捕获 `$HOME` 环境变量或 `$100` 金额（#109）。
- **setup-rules DevOps 垂直切片规则覆盖 spec 与能力地图**：改写 `skills/setup-rules/assets/conventions/devops.md` 垂直切片条款，将作用范围明确提前至 spec、能力地图与实现，要求每个增量跨前后端与数据层可立即端到端验证，点名禁止按前后端、技术层或应用目录水平拆分（仅独立 UI 还原与交付拆出），修复原规则仅写 `development` 导致 spec 拆分阶段不生效的问题（#99）。
- **addyspec `spec` Phase 0 能力地图按业务能力纵切**：`skills/addyspec/SKILL.md` 的 `## Supplements` 新增 `spec` 补充规则，明确 Phase 0 产出 `spec/capability-map.md` 时按端到端业务能力纵切（每个模块 spec 覆盖验证该能力所需的全部前后端与数据层），禁止按前后端、技术层或应用目录水平拆分，仅豁免独立 0→1 UI 还原与 `spec/SPEC-delivery.md`（#98）。
- **nestjs-best-practices `db:generate` pnpm 直接传参规范**：`rules/db-migration-generate-not-push.md` 补充经 pnpm 调用 `db:generate` 时直接传参（如 `pnpm --filter <pkg> db:generate --name <slug>`）、不要附带 npm 风格 `--` 分隔符（避免 pnpm 将 `--` 原样透传破坏 `drizzle-kit` 参数解析），并重建 `skills/nestjs-best-practices/AGENTS.md`（#96）。
- **nestjs-best-practices 补充 `gaussdb-nodejs` 与标准 PostgreSQL 握手协议不兼容约束**：`rules/db-gauss-driver-selection.md` 的 Denylist 新增禁止以 `gaussdb-nodejs` 直连标准 PostgreSQL（如 `postgres:16`）的条目，说明驱动硬编码发送 Gauss 启动协议 `3.51`（`0x33`）会被 PG 回复 `0x76`（`received invalid response: 76`）并要求本地使用 openGauss；同步更新 `SKILL.md` 规则索引并重建 `AGENTS.md`（#92）。
- **devops-best-practices 更新本地 openGauss 示例为 `enmotech/opengauss-lite` 并补充白名单与 MOT NUMA 避坑**：`rules/compose-parameterize-env.md` 将被 DaoCloud 白名单拒绝的 `opengauss/opengauss:5.0.0` 示例替换为 `${OPENGAUSS_REGISTRY:-docker.io}/enmotech/opengauss-lite:${OPENGAUSS_IMAGE_TAG:-5.0.3}`，注明完整版在非 NUMA 容器虚拟机（如 Apple Silicon / OrbStack）会触发 MOT 初始化崩溃且白名单拒绝命名空间时应为单服务提供默认 `docker.io` 的可覆盖镜像源变量；同步对齐 `rules/compose-optional-behind-profile.md` 示例并重建 `AGENTS.md`（#93）。
- **self-improve agy 工具报错正文为空时回退提取 `error_details`**：`scripts/runtimes/agy.py` 处理工具结果步骤（`field 140`）时，在 `field 140.2.1` 正文为空且 `steps.error_details` 非空时依次回退提取 `error_details` 的 `field 2`/`3`，恢复 `[N] ERROR` 可读报错预览并消除空串导致的假 `[repeat-error]` 聚合（#89）。
- **self-improve agy 显式 ID 查表放行子 Agent 与过滤非启动类 subagent 工具**：`scripts/runtimes/agy.py` 的 `find()` 仅在未指定会话 ID 时限制 `nesting_depth = 0`，显式传入 ID 时放行子 Agent 会话以便直接复盘 `[HEAVY-AGENT]`；`events()` 排除 `manage_*` / `define_*` 工具避免 `manage_subagents` 产生假 `AGENT` 行，并优先提取 Antigravity `invoke_subagent` 的 `Role` 与 `Prompt` 作为可读摘要（#87）。
- **self-improve agy 子 Agent 时间戳、模型回退与截断提示头剥离**：`scripts/runtimes/agy.py` 不再把 `gen_metadata.11`（单次调用耗时 Duration）误当作时间戳，`subagents()` 改从 `steps.metadata` 提取真实起止时间，修复子 Agent `wall` 失真与 `start` 落到 1970 年导致轮次和 `[skill-cost]` 漏计子 Agent Token 的问题，并过滤末尾失败调用产生的 `unknown` 模型名；同时在 `field 140` 结果解析中剥离 Antigravity 超长输出截断提示头，恢复报错预览并消除假 `[repeat-error]` 聚合（#82）。
- **self-improve digest 跳过 `api-request-blob` 记录**：Claude Code 2.1.312 起每次请求另写一条无 `usage` 的 `api-request-blob` 副本，`runtimes/claude.py` 在 `events()` 与 `subagents()` 中跳过该记录类型，消除误报的 `[retry]`、重复的 `SKILL`/`AGENT` 行与翻倍的 `calls` 计数（#44）。
- **self-improve agy 适配器数据目录发现与 `@` 路径匹配**：`scripts/runtimes/agy.py` 不再硬编码 `~/.gemini/antigravity`，新增 `roots()` 自动发现 `$AGY_HOME`、`~/.gemini/antigravity`、`~/.gemini/antigravity-cli` 及 `~/.agy*/.gemini/antigravity*` profile 目录（兼容 `$HOME` 指向 `.agy*` 时向上发现父级主目录），`from_path()` 从传入的 `.db` 或 `brain/<cid>/...` 路径推导实际根目录与会话 DB（同步扩展 `runtimes/__init__.py` 自动识别 `brain/.../transcript*.jsonl`），且 `find()` 同时匹配字面 `@` 与 `%40` 两种 URI 编码，修复含 `@` 工作区路径与多 profile 下 `matched 0` 及打开 DB 失败问题（#75）。
- **design-to-code 覆盖全部浮层模板、流体缩放补偿与复合控件陷阱**：Step 2 `visual-targets.mjs` 扩为覆盖每类浮层模板（表单/详情抽屉、确认弹窗、子弹窗、下拉框、悬停浮窗、吐司）与输入框聚焦态，Step 4 将全局比例漂移（丢弃原型流体单位/`zoom`）、浮层容器错配（抽屉/弹窗）和触发方式错配（`hover`/`click`）明确归为缺陷而非认可偏差；Fidelity checklist 补充复合输入框清除按钮/内层 `focus-visible:outline-none` 及同抽屉切页核验；Traps 新增流体缩放下 Radix 弹层 `zoom` 坐标补偿与自定义前缀工具类被 `tailwind-merge` 剔除两项避坑规则（#78）。
- **self-improve agy 退出码误报**：`runtimes/agy.py` 改为仅在命令输出分隔行（`Command output:` / `Output:` / `Stdout:`）之前的状态头按行匹配 `(?:The c|C)ommand exited with code <n>`，兼容 CLI 与 IDE 格式，不再因 `stdout` 或文件正文包含历史报错文本误标 `ERROR`（#69）。
- **addyspec `quick` 文档提交暂存范围**：`references/quick.md` 保持第 3 步纯代码提交不变，改为在第 5 步 `docs(quick)` 提交中明确一并暂存已更新的项目约定日志（如 `CHANGELOG.md`、`PROMPTS.md`），对齐 `setup-rules` 文档/日志合并提交约定并保留干净代码回滚（#60）。
- **self-improve agy 适配器调用归属、缓存 Token 与压缩统计**：`runtimes/agy.py` 改用结果步骤 `metadata.4.1` 中的真实 `call_id` 关联工具结果，避免 API 流中断导致 FIFO 队列永久错位误报其他工具出错；输入 Token 合并缓存命中项 `u.5`，并识别 `step_type=23` 上下文压缩事件。
- **design-to-code `visual-check.mjs` `classCheck()` 完整选择器边界匹配**：改用 `(?<!\\)\.<sel>(?![\w\\-])` 正则校验替代裸 `css.includes()`，避免失效类名命中更长生成类名的前缀子串（如 `text-table-head` 误命中 `.text-table-header`）而在 `smoke` 中漏报（#52）。
- **design-to-code 自定义字号与 `.visual-check/` 忽略规则**：`references/design-md-mapping.md` 第 6 节补充将自定义 `fontSize` 与 `boxShadow` 键经 `extendTailwindMerge` 注册进 `cn()`，避免默认 `twMerge` 将未知 `text-*`/`shadow-*` 误判为颜色类而丢弃配对颜色类；`SKILL.md` Step 4 要求在 `.gitignore` 与 linter 配置中同时忽略 `.visual-check/`，避免扁平 `eslint.config.*` 扫描构建产物触发 OOM（#50）。

## [v1.0.0] - 2026-11-30

### Added

- **addyspec `fast` 子命令**：对标 `gsd-fast` 新增本地内联子命令 `/addyspec fast [args]`（无上游 skill 依赖，`references/fast.md` 不受 `scripts/sync.sh` 覆盖），面向 ≤3 文件的琐碎改动提供读代码门禁（超范围或涉及后端值语义时提示升级 `/addyspec quick`）、编辑前目标文件脏状态检查、精准文件原子提交，以及在 `tasks/quick/README.md` 已存在时追加单行 `fast` 记录并单独提交；`SKILL.md` 将 `description` 与引言统一为 `local commands`、`Dispatch` 第 3 步兼容空 `Skills` 列；`setup-rules` 的 `addy.md` 同步注明琐碎 fast 改动跳过 `/ponytail full`。

- **addyspec `quick` 子命令**：新增本地直调子命令 `/addyspec quick [args]`，校验已安装后调用 `incremental-implementation` skill；`Dispatch` 第 4 步使 `local` 行同样遵循 `Supplements`，并在 `Supplements` 要求实现前遇不明确需求先访谈确认、按独立 quick slice 执行且不依赖、不读取、不修改 `tasks/plan.md` 与 `tasks/todo.md`。

- **devops-best-practices Kubernetes Nginx Ingress 规范与双轨校验**：新增规则 `deploy-ingress-nginx`，统一使用 `networking.k8s.io/v1`、团队默认 `spec.ingressClassName: nginx`（取代旧 `kubernetes.io/ingress.class` annotation）、默认无 `spec.tls`（仅按 `deploy/README.md` 开启）、文件头保留 HuaweiCloud CCE 文档链接注释、路由含显式 `host` / `<path>` / `pathType: Prefix` / 数值型 `port.number`，并规范 Kustomize（base 省略环境 `namespace`、overlay patch 覆盖 `host`）与 Helm 双轨结构；同步更新 `references/delivery.md`（访谈项、`deploy/README.md` 清单及双轨 Ingress 骨架）、`scripts/k8s-parity.py`（增加 Ingress `ingressClassName`/`rules`/`tls` 一致性校验）、`deploy-kustomize-helm-parity`、`SKILL.md`（规则总数增至 34 条）、`rules/_sections.md` 并重建 `AGENTS.md`。

- **addyspec `debug` 子命令**：新增本地直调子命令 `/addyspec debug [args]`，校验已安装后纯透传调用 `debugging-and-error-recovery` skill；不写入 `references/commands/`，并在 `Sync` 注明同步上游快照时保留 `local` 行直至上游提供同名 command。

- **addyspec**：新增用户手动触发的 skill，`/addyspec <command> [args]` 等价于 addyosmani/agent-skills 的 `/<command> [args]`（`spec`、`plan`、`build`、`test`、`review`、`code-simplify`、`ship`、`constraints`、`a11y`、`webperf`，`planning` 为 `plan` 别名）；原样 vendor 上游 10 个 command 与 5 个 persona（快照 `e997ac5`，附上游 MIT `LICENSE`），执行前校验所需 agent-skills skill 已安装（缺失则停止并提示 `npx skills add addyosmani/agent-skills`），以 Adapter 映射 `agent-skills:<name>`、persona subagent 与上游路径；`scripts/sync.sh [ref]` 手动同步快照。

- **devops-best-practices process-compose Unix Socket 规范与 .gitignore**：新增规则 `proc-uds-socket-path`，以项目级 Unix Domain Socket（`-u .process-compose.sock`）规避默认 9876 端口在多项目并行时的冲突，强调在 `.gitignore` 忽略 `*.sock`，并指出禁用 `--no-server` 与裸 `-U` 的踩坑点；`proc-deps-via-compose-wait` 与 `dev-env.md` 启动入口命令同步更新为 `-u .process-compose.sock`；`setup-rules` DevOps 约定同步更新开发环境单入口启动命令。

- **setup-rules Prompts 约定与 SDD 源解耦**：`core.md` 将 `### Changelog` 合并升级为 `### Changelog & Prompts`，统一定义根目录 `PROMPTS.md` 格式（`# PROMPTS`、`| Time | Prompt |`、`YYYY-MM-DD HH:mm`、`<br>` 换行与会话内追问融合）；移除独立的 `sdd/prompts.md`，由各 SDD 约定（Matt、Superpowers、GSD、Addy）按需基于 `skills-lock.json` 的 `source` 独立声明提示词记录条件，彻底消除多 SDD 间的规则交叉污染。
- **setup-rules Addy 约定**：新增可选约定 `addy.md`，集成 Addy Osmani agent-skills 规范并排在 Matt 与 Superpowers 之间；`spec-driven-development`、`planning-and-task-breakdown`、`incremental-implementation`、`test-driven-development`、`code-simplification` 执行后提交，`incremental-implementation` 与 `code-simplification` 后触发 `self-improve` 复盘；当前 plan/todo 位于 `tasks/plan.md` 与 `tasks/todo.md`，已完成的归档至 `tasks/done/<module>-plan.md` 与 `tasks/done/<module>-todo.md`；每完成任务在 `todo.md` 打勾并同步 `plan.md` 状态与摘要，浏览器任务经 `browser-testing-with-devtools` 验证；`devops.md` 表格补齐 Addy 的 Backfill 与 Delivery 链路。

- **nestjs-best-practices**：新增 NestJS 11 + Drizzle + GaussDB/openGauss 基线，54 条规则分 9 类。分层为 Controller → Service → Repository；认证为全局 JWT 默认拒绝；密码为 argon2id；国密走 `sm-crypto-v2@2`；主键为应用侧 Snowflake（`bigint`，线上 `string`）；驱动为 `pg` 别名指向 `gaussdb-nodejs@0.2.3`；迁移为 `drizzle-kit generate` 加拓扑 overlay，由一次性任务执行；响应信封与 6 位错误码对齐 Spring 的 `R` / `RList` / `RPage`。
- **spring-boot-best-practices Gauss 驱动与依赖规则**：新增 `db-gauss-driver-selection`，列出 openGauss / GaussDB 的 JDBC 与 R2DBC 坐标白名单（含驱动类、URL 前缀、MyBatis-Plus `DbType`），禁用空 JAR 版本（`V2.0-8.218.0`、`505.2.1.SPC0800`）、第三方私服坐标 `com.huawei.gaussdb:gaussdb-jdbc`、`gaussdb-r2dbc:1.0.0.RC1` 与 `r2dbc-postgresql`，新项目 openGauss 用 `-og` 变体；新增 `db-gauss-dependency-scope`，驱动与 Flyway 只在使用的模块声明、版本由父 POM 与 `flyway.version` 统一管理，并说明 profile 依赖继承与 `activeByDefault` 抑制陷阱。
- **setup-rules Git 提交约定**：省略 `Co-authored-by` 署名。
- **setup-rules 原型模板约束**：原型工作区约束模板新增避免不必要的二级标签与说明文案，由排版布局表达含义。
- **write-great-skill**：新增技能，从根 `CLAUDE.md` 提炼 Skill Evals 与 Skill Workflow 的通用部分：eval 规则、按触发方分门控、起草 → 润色 → 压缩 → 验证 → 交付五步；新增省 token 方案：eval 一律交给 Sonnet（`effort: high`）subagent 执行，无 skill 基线只跑新增或改动的 eval 并以 `evals/benchmark.md` 缓存，迭代只重跑受影响的 eval，执行者看不到 expectations，评分走脚本或 Sonnet grader，第 4 步只重跑 with-skill，交付交给新的 Sonnet subagent；默认跳过 `skill-creator` 的 HTML viewer 与 description 优化循环。
- **devops-best-practices 开发环境与交付链路 playbook**：新增 `references/dev-env.md`，首个依赖随任务同时建 `docker-compose.yml` 与 `process-compose.yml`，已有项目缺任一文件时先凭证据盘点依赖与进程、给出补齐方案并询问先补还是跳过；新增 `references/delivery.md`，交付链路独立成 phase/spec，先访谈再把事实写入 `deploy/README.md`，按 `deploy/` 布局产出 Dockerfile、Drone、Kustomize 与 Helm。新增规则 `deploy-kustomize-helm-parity`（两套部署逐环境渲染一致，附 `scripts/k8s-parity.py` 只比对 key 不比对值）与 `proc-deps-via-compose-wait`（`process-compose up -D` 为唯一入口，一次性 `deps` 执行 `docker compose up --wait`）；description 扩展触发场景，并补充 evals。
- **setup-rules DevOps 约定**：新增可选约定 `devops.md`，排在 Karpathy 与 GSD 之间；首个依赖随任务建开发环境，缺开发环境时先给补齐方案并询问先补还是跳过，交付链路独立成单元，涉及开发环境或交付文件的计划在 Done 中校验 `docker compose config -q` 与 `k8s-parity.py`；按 GSD（`gsx --quick` / 新增 phase）、Matt（`/implement` quick task / 无 UI 流水线）、Superpowers（当前会话单独提交 / 修订 SPEC 后在当前里程碑追加 phase）分别路由，并补充 evals。
- **backport-prototype**：新增技能，逐页全量结构比对已上线前端与 `products/prototype/`，一次性回补前端有、原型缺的页面、字段、操作与文案；跳过数据接线、DESIGN.md 或 `progress.md` 认可的视觉差异（restyle 应用跳过全部视觉），权限守卫只记为 `fspec` 前置条件素材；原型独有内容若为待开发项则保留，否则询问是否已在代码中移除；条目以「回补已上线前端：」记入原型 CHANGELOG 的 `[Unreleased]`，多产品线加 `**<Line>**：` 前缀，最后提示 `/fspec products/prototype/`。
- **re-spec**：新增技能，依据新确认的 fspec V 文件修订需求 spec，支持 matt 本地 `.scratch/<feature>/spec.md`、GitHub Issue（经 `gh`）与 superpowers `SPEC.md`；对齐用户故事、决策与 Out of Scope，沿用 fspec 术语，界面细节只引用 `CURRENT.md` 不复制，回补条目与 Testing Decisions 不动；V 仍为 draft 时停下，无新 V 时报告已对齐；写入前先确认改动清单（用户预先授权则先写无歧义改动再提问），可在新会话运行，必要时回原 `/to-spec` 或 `/brainstorming` 会话。
- **setup-rules 约定接入 backport-prototype 与 re-spec**：Matt 规格流水线以 `/backport-prototype`、`/re-spec <spec>` 取代手工回补与修订 spec，所有步骤默认开新会话；Design 约定回补走 `backport-prototype`、新页面链路加入 `re-spec`，两者完成后提交；Superpowers 约定 UI 里程碑在 `reviewed` 与 `writing-plans` 之间走原型 → `fspec` → `re-spec` → `stitch-extract-design-md` → `design-to-code`。
- **setup-rules Matt 约定 `/implement` 收尾**：实施 `/to-tickets` 的 ticket 时，在实现提交中勾选已满足的验收项并将 Status 置为 `resolved`，未全部满足则保持原状态并说明原因；无 spec/ticket 的小改动（quick task）先提交代码，再在 `.scratch/state.md` 的 `## Quick Tasks` 表（ID `YYMMDD-xxx` | Description | Commit | Status）追加一行单独提交，参考 gsd 的 `gsd-fast`/`gsd-quick`。
- **setup-rules 规格流水线约定**：Matt 约定新增 Spec Pipeline，分正向（`/to-spec` → 原型 → `/fspec <prototype>` → 修订 spec → `stitch-extract-design-md` → `/design-to-code` → `/to-tickets <spec>`）与反向（先改前端，再择机回补原型并走 `fspec` 链）两条路径；修订 spec 回到 `/to-spec` 会话，其余步骤开新会话，以 spec 正文加评论交接。Design 约定原型 CHANGELOG 改用 Keep a Changelog，记入 `[Unreleased]`，由 `fspec` 切为同号 `[V<n>]`，多产品线条目加 `**<Line>**：` 前缀。
- **doc-writing-best-practices 参考链接规则**：新增 `struct-reference-links`，全文链接超过约 5 个或同一目标被多次引用时改用折叠式参考链接 `[文本][]`，定义集中文末、按 HTML 注释分组（本地文件在前、URL 在后），并补充 evals。
- **skillsw clean**：`./skillsw clean` 移除上游已改名/删除的 lock 条目及不在 lock 中的旧 skill，`./skillsw clean install` 清理后恢复，Core 规则改用后者。
- **github-pr-merge 按建议修改 PR**：决策新增「Apply suggestions」，选中即把评审建议推到 head 分支并 Re-review；建议已应用、无建议或 fork PR 时不显示。「Request changes」更名「Other changes」，处理建议之外的修改；选项固定按 Apply suggestions → Other changes → Merge → Reject 排列。
- **setup-rules 设计图片与品牌资源约定**：Design 约定新增设计稿存放于 `products/design/drafts/`、按 `<小写项目名>-` 前缀与 `-vN` 版本命名，Logo 定稿为 `assets/logo/logo.png`，favicon 为 64x64 的 `assets/icon/favicon.ico` 并保留原图 `favicon.png`。
- **setup-rules Core 按 zsh 语义写 Shell 命令**：glob 与以 `=` 开头的词加引号、`[` 前写 `${var}`、不以 `path` 作变量名，避免 macOS 上命令报错或检查脚本静默空跑。
- **setup-rules Superpowers 约定验 README 命令**：计划给 README 里的 shell 片段写验收时，直接跑 README 原文，不再另抄一份到计划里。
- **setup-rules Superpowers 约定：SDD 控制器按段读计划**：执行计划时控制器只按 grep 或行号读前言、全局约束和各任务的 Files / Interfaces / Done，派发前的冲突扫描交给独立 subagent，不再整份读入。

### Changed

- **setup-rules 移除内置 `skillsw` 并改引导安装独立仓库**：`skillsw` 拆出至独立项目 [JinsYin/skills-wrapper](https://github.com/JinsYin/skills-wrapper)（npm 包 `skillsw`），移除 `skills/setup-rules/assets/skillsw`、`catalog.json` 中的 `skillsw` adapter 及 `setup_rules.py` 对应建议项；`setup-rules`（`SKILL.md` 与 `core.md`）、`self-improve` 与根 `CLAUDE.md` 同步更新为 `skillsw install --clean` / `skillsw install` / `skillsw update` 用法并引导安装 `skills-wrapper`。

- **setup-rules 流程重构、脚本化与三模式拆分**：新增单一清单源 `assets/catalog.json` 与零依赖 Python 执行脚本 `scripts/setup_rules.py`（提供 `inspect`、`plan`、`apply`、`auto-update` 四个子命令，内置 `CLAUDE.local.md` 字节级拼装与自定义 H2 保留、单次合并 `.gitignore`/`.cursor/hooks.json`/`.claude/settings.json`、4 端敏感守卫与旧配置迁移、无 `__pycache__` 语法校验、`git check-ignore` 及 4 端合成 JSON smoke test）；重写 `SKILL.md` 为三模式——`/setup-rules`（1–2 轮分组访谈 + 确认清单，不再全文打印 `core.md`，保留全部目录选项）、`/setup-rules update`（基于现状与 `skills-lock.json`/路径推断建议的交互式增量更新）及 `/setup-rules auto-update`（原无感刷新），同步更新 `references/sensitive-file-access.md`、`skills/self-improve/SKILL.md` 与根 `CLAUDE.md`。

- **doc-to-md 转换格式增强、图片提取、源结构检查与精简**：`scripts/convert.sh` 改用 `markitdown --keep-data-uris` 默认提取嵌入图片（支持 `--no-images`、`-r`/`--recursive`、`-o`/`--out-dir`），前置校验 `markitdown`，以 `python3 -B` 避免 `__pycache__` 污染，改用 `markdownlint-cli2` 原生 `:literal` 路径前缀并输出每文件 `STATS` 与 `LINT_SUMMARY` 分诊摘要，修复纯 `.md` 目录退出码、含点目录无扩展名路径、同名冲突（`COLLISION`）、`--lint-only` 大小写与扫描版 PDF 空输出检测（`EMPTY_OR_SCANNED`），新增 `--inspect [--render]` 调度零依赖 `scripts/inspect_source.py`（读取 DOCX/XLSX/PPTX/EPUB XML 标题、合并单元格与表结构，可选 `soffice` 渲染临时 PDF）；`scripts/postprocess.py` 扩展字符规范化（`\x0c`/BOM/NBSP/全角缩进）、base64 与 EPUB 图片去重落盘 `<主名>_assets/`、Word 锚点/空标签/反斜杠过度转义/非法加粗空格/PPTX 幻灯片与 Notes 清理、DOCX/XLSX 假空表头提升与 `NaN`/`Unnamed:` 清理、PDF 碎空格与中英文硬换行合并、无歧义中文全角标点与中英文空格及标题尾标点清理，并修复 `drop_empty_table_rows`、`fence_json_blocks`（不再误围栏 `[1]` 与含括号字符串）与 `reformat_toc` 吞正文的 bug；`assets/markdownlint.jsonc` 收紧 `MD033` 仅放行安全与表格标签；`SKILL.md` 移除 `disable-model-invocation` 放开自然语言触发，大幅精简去冗余并收紧结构类 lint 清零门禁与中文排版边界。

- **devops-best-practices 改用英文并精简**：`SKILL.md`、`rules/_sections.md`、34 条 `rules/*.md`、3 份 playbook（`references/`）与 `scripts/{build.sh,k8s-parity.py}` 全部改写为精简英文并重新生成 `AGENTS.md`；`SKILL.md` 更新触发描述并补充 7 项 `Silent failures` 核对清单与完成标准；保留 `.drone.yml` 中文注释规范与骨架示例，去重 `deploy-ingress-nginx`、将遗留的 `dap`/`DAP_CRYPTO_SM4_KEY` 示例泛化为 `app`/`APP_CRYPTO_SM4_KEY`，并修复 `scripts/build.sh` 误降级围栏代码块内 `##` 标题。

- **doc-writing-best-practices 重构为单文件 `doc-style`**：将多文件结构（`rules/`、`scripts/build.sh`、`AGENTS.md`）收拢为单文件 `skills/doc-style/SKILL.md` 并更名为 `doc-style`；合并 `cjk-latin-spacing` 与 `cjk-number-spacing` 为 `CJK spacing`（9 条规则精简为 8 条，保留全部中文示例），移除 `Code-fence language tags` 常见语言清单，统一参考链接阈值为 `> 5 links`，补充 `CI/CD`、`HTTP/2`、`read/write` 固定技术斜杠例外，收窄 `description` 触发并增加英文文档、agent 文档与单行 commit 排除项；同步更新 `README.md` 与 `skills/write-fspec/SKILL.md` 引用并移除旧目录 `skills/doc-writing-best-practices/`。

- **setup-rules 统一双层敏感访问控制（文件、Worktree 与受保护分支）**：新增零依赖 Python 共享守卫脚本 `assets/hooks/sensitive-guard.py` 并重构 `references/sensitive-file-access.md` 与 `SKILL.md`；以 `.agents/sensitive-access.json`（`filenames` / `files` / `dirs` / `branches`）作为唯一策略源，保留 `.env` / `.env.dev` / `.env.test` / `.env.prod` 显式文件名默认集，选中 `DevOps` 约定时同步预选 `.worktrees/deploy` 与 `deploy` 分支并在 `.gitignore` 增加 `/.worktrees/`；Layer 1 区分裸文件名、相对文件与递归目录精确编译至 Codex、Claude Code（补齐 `Grep`/`Glob`）、Cursor 与 Antigravity（移除全局 `~/.gemini/antigravity-cli/settings.json` 写入）；Layer 2 挂接 4 端项目级 `PreToolUse` / `before*` Hook 及可选 `~/` 用户全局 Shim（借 `git-common-dir` 跨 worktree 溯源并自动去重），实现误入 `.worktrees/deploy` 启动 Agent 零例外熔断、平衡模式 Git 分支读/切与 `.git` 底层读取拦截，以及 `setup-rules update` 对已有敏感配置老项目的全量自动迁移与刷新。

- **doc-writing-best-practices 改用英文**：`SKILL.md`、`rules/_sections.md`、9 条 `rules/*.md` 与 `scripts/build.sh` 改写为精简英文并重新生成 `AGENTS.md`；定位仍专用于中文技术文档，保留 3 条 `cjk-*` 规则与全部规则中的中文示例；对齐 `_sections.md` 按影响级别排序（`content` → `struct` → `cjk`），修复 `scripts/build.sh` 误降级围栏代码块内 `##` 标题及 `cjk-number-spacing`、`cjk-latin-spacing`、`content-example-copy-ready` 中的示例瑕疵。

- **setup-rules `PROMPTS.md` 合并提交约定**：`core.md` 在 `### Changelog & Prompts` 明确要求将 `PROMPTS.md` 与 `CHANGELOG.md`、文档或任务变更一同提交（代码与文档拆提交时优先合入文档/变更日志提交），仅在无其他待提交变更时兜底单独提交且严禁 `--amend` 已有提交；四个 SDD 约定（`gsd.md`、`matt.md`、`addy.md`、`superpowers.md`）同步将提示词记录时机调整为 `before final commit (else on completion)`，并放行 `matt.md` quick task 与 `superpowers.md` 计划收尾文档提交携带 `PROMPTS.md` / `CHANGELOG.md`。

- **devops-best-practices 内网 CI 工具镜像规范与 Drone 直连 K8s 部署 playbook**：`ci-build-inside-container` 补充内网/离线 CI 构建与部署工具镜像按原路径经 `save -> load -> push` 中转及私有仓库公开可见性/Runner 拉取鉴权说明（避免 `denied: You may not login yet`）；`ci-kaniko-image-build` 与 `ci-anchor-repeated-values` 将工具镜像收敛至 `global-variables:` 完整 anchor（`KANIKO_IMAGE`/`DEPLOY_IMAGE`）并阐明 Drone YAML anchor 不可拼接及 `envsubst` 仅支持内置 `DRONE_*` 的约束；`ci-explicit-event-scope` 补充生产 `promote` 强绑定 `when.ref: [refs/tags/*]` 与 `depends_on: [clone]` 以及 `when:` 仅 AND 的权衡；新增按需加载 playbook `references/direct-deploy.md`（4 步流水线、CI Secret `.env` 按 `base/` 动态白名单分流、`deploy.env.example` 与 `.env.example` 对齐、两阶段滚动与离线 `--dry-run <env> <env-file>`、按 Namespace 隔离最小权限 RBAC 及跳板机可独立运行的 kubeconfig 生成脚本），同步更新 `references/delivery.md`、`SKILL.md` 并重建 `AGENTS.md`。

- **devops-best-practices 内网零 OS 下包、镜像源变量隔离与非 root 细节加固**：`image-tz-explicit`（升为 HIGH）改为优先选用已内置 `tzdata` 的基础镜像实现构建期零 OS 下包并强断言 `/usr/share/zoneinfo/Asia/Shanghai` + `/etc/localtime`，明确断公网 CI 禁止空透传 `ALPINE_MIRROR` 或对预装镜像重复跑 `apk`；`ci-anchor-repeated-values`、`ci-kaniko-image-build` 与 `references/delivery.md` 移除默认的 `ALPINE_MIRROR_ARG` 空透传样板，仅在确认内网存在 OS 包源且确需下包时引入；`image-base-registry-arg` 明确 `BASE_REGISTRY` 含尾斜杠前缀且不把 `/library/` 写死在 `FROM`，`compose-parameterize-env` 与 `references/dev-env.md` 将 Compose 纯主机名镜像站变量更名为 `DOCKER_REGISTRY_MIRROR` 以消除同名语义冲突；`image-nonroot-explicit-uid` 将 `USER app` 改为数字 `USER 1000:1000`（规避 K8s `runAsNonRoot` 报错）、补充官方 `node` 复用与 Alpine `addgroup`/`adduser` 差异及非 root Nginx `port_in_redirect off; absolute_redirect off;` 提示；`references/delivery.md` 补全 Addy 流程、CI 网络边界与内网可用基础镜像 tag 访谈项以及 `--platform linux/arm64` / `--network none` 离线 UID/时区冒烟校验，同步更新 `SKILL.md` 并重建 `AGENTS.md`。

- **setup-rules Addy 约定 `self-improve` 触发范围收窄**：`addy.md` 明确仅计划任务（`planned tasks`）的 `incremental-implementation` 与 `code-simplification` 完成后触发 `self-improve`，跳过 quick slice 与琐碎 fast 改动。

- **addyspec `quick` 文档落盘工作流与 setup-rules Addy 约定联动**：新增 `skills/addyspec/references/quick.md`（不受 `scripts/sync.sh` 覆盖），为 `/addyspec quick` 引入参考 `gsd-quick` 的项目文档流——编码前访谈澄清并写入 `tasks/quick/<YYMMDD-xxx>-<slug>/plan.md`，经 `incremental-implementation` 独立提交代码后生成含 `status` frontmatter 与 code commit 的 `summary.md`、追加 `tasks/quick/README.md` 索引表并单独提交文档；`SKILL.md` 的 `Dispatch` 第 4 步改为按需读取 `local` 行标注的 `references/<command>.md` 并移除 `Supplements` 中的 `quick` 规则，`Sync` 注明保留 `references/<command>.md`；`setup-rules` 的 `addy.md` 同步说明 quick slice 记录于 `tasks/quick/` 且不触碰 `tasks/plan.md` 与 `tasks/todo.md`。

- **addyspec `spec`/`plan`/`build` 补充指令**：在 `SKILL.md` 新增 `Supplements` 节并接入 `Dispatch` 第 4 步（随 `SKILL.md` 保留，不被 `scripts/sync.sh` 覆盖）；`spec` 与 `plan`（含 `build auto` Step 3）遇不明确需求先访谈确认；`build` 在实现前若 `tasks/plan.md` 状态未批准（非 `Approved`/`In Progress`/`Completed`），先更新为 `Approved` 并仅提交 `tasks/plan.md`（`build auto` 延至 Step 4 批准后执行，Step 3 新建的 plan 并入其 preparatory commit）。
- **devops-best-practices Drone CI YAML 规范全面升级**：参考生产实践统一 `.drone.yml` 基线并保留团队默认值（`plugins/kaniko:1.13.7`、`platform: linux/arm64`、`skip_tls_verify: true`），域名与 secret 名脱敏并继续由 `deploy/README.md` 维护项目事实；新增 `ci-kaniko-image-build`（强制钉版本 Kaniko、必填 `DRONE_OUTPUT` 防空路径报错、`context: .`、镜像源 `build_args` 注入及准离线 `tar_path` 可选模式）、`ci-drone-platform-explicit`（显式声明顶层 `platform`）、`ci-drone-dag-parallelism`（独立构建步并行与后置聚合步 `depends_on` DAG 及串行/并行模式切换陷阱）、`ci-drone-annotated-steps`（文件头总览与每步用途/触发/凭据注释）；更新 `ci-anchor-repeated-values`（统一顶层 `global-variables:` 收敛 registry/repo/dockerfile/tag/镜像源/`DRONE_OUTPUT`，取代 `x-*`）与 `ci-explicit-event-scope`（同时强制顶层 `trigger` 的 `ref`+`event` 与步骤级 `when.event`/`target`）；同步更新 `references/delivery.md` 访谈项与 Kaniko 骨架、`SKILL.md`（description 补充 `Kaniko`、规则索引增至 33 条）并重建 `AGENTS.md`。
- **setup-rules Addy 阶段编排与交付链路约定**：`addy.md` 新增两条阶段约束——0→1 含 UI 项目在骨架与基础设施完成后、业务前端开发前插入独立 UI 还原阶段（仅执行 `spec-driven-development` 产出 `<spec.md>`，跳过 plan/build 直接调用 `/design-to-code <spec.md>` 按 `fspec` 还原 `proto` 分支/worktree 原型）；首个 SPEC 涉及部署交付时将其拆为所有业务完成后的独立阶段（`spec-driven-development` 产出 `spec/SPEC-delivery.md` → `planning-and-task-breakdown` → `incremental-implementation`），`devops.md` 同步补全该三步交付链路。
- **devops-best-practices docker-compose 环境变量默认值与 :? 禁用**：`references/dev-env.md`、`compose-parameterize-env` 与 `setup-rules` DevOps 约定要求 `docker-compose.yml` 环境变量一律提供安全可启动的默认值（镜像源默认 `${BASE_REGISTRY:-docker.m.daocloud.io}`），严禁使用 `${VAR:?err}` 或 `${VAR?err}` 破坏开箱即用，并补充正反示例。
- **setup-rules Addy 约定去除冗余命令别名**：`addy.md` 与 `devops.md` 移除 `/spec`、`/plan`、`/build`、`/test`、`/code-simplify` 等命令别名及 skill 命名前置斜杠，直接对齐底层 skill 名称。
- **setup-rules Design 约定与原型工作区解耦**：精简 master 分支的 `design.md` 规范，仅保留设计交付物契约（`products/design/DESIGN.md`）、原型管线与 Visual Freeze 约束；原型制作细则、`CHANGELOG.md`、图稿 `-v2/-v3` 规范等迁移至 `templates/proto/AGENTS.md`（安装至 `.worktrees/proto/products/prototype/AGENTS.md`）；`setup-rules` 增加对 `.worktrees/` 忽略与 `proto` 原型工作区 `AGENTS.md` 的安装与更新；`backfill-prototype` 优先从 `.worktrees/proto/products/prototype/` 定位原型。
- **setup-rules SDD 约定集成 Ponytail 门禁**：在 Superpowers、GSD、Addy、Matt 的 SDD 约定中增加单行规约，在规划（plan/tickets）、执行（executing/build/implement）、TDD、调试（debug）和分支合并复审节点显式调用 `/ponytail full`；GSD 明确跳过 `--fast` 琐碎修改。
- **setup-rules SDD 约定目录归拢**：将 `addy.md`、`gsd.md`、`matt.md` 与 `superpowers.md` 移入同级 `sdd/` 目录（`assets/conventions/sdd/`），`setup-rules/SKILL.md` 同步更新约定源路径匹配与文件清单。
- **setup-rules 约定结构与前端实现约束**：将 `core.md` 的 `Development` 章节迁移至 `devops.md`，`devops.md` 原环境与交付内容划分至 `Operation` 章节；`devops.md` 的 `Development` 章节新增约束：所有前端实现必须基于 `/design-to-code` 还原代码且不调整样式布局，缺失页面、弹窗、抽屉等代码时必须采访确认样式和布局。
- **setup-rules 纵向切片约定移至 Development 并加强**：将「按特性纵向切片」从 Git 移动至 Development，强化为必须端到端按特性纵向切片并在进入下一特性前形成可测试单元，严禁跨特性横向分层开发。
- **nestjs-best-practices Node 运行时基线**：Node 版本基线由 22 升级为 24。
- **spring-boot-best-practices Gauss 规则统一命名**：`db-opengauss-dialect`、`db-opengauss-flyway-set-role` 更名为 `db-gauss-dialect`、`db-gauss-flyway-set-role`，与 `db-gauss-driver-selection`、`db-gauss-dependency-scope` 统一前缀；方言规则标题改为 Gauss-family，路由表改为列出具体规则名。
- **spring-boot-best-practices Flyway SET ROLE 规则**：`db-gauss-flyway-set-role` 补充按 URL 直连时的 `handlesJDBCUrl` / `getDriverClass`，按实测修正各驱动上报的产品名，禁用 `db-migration-gauss-flyway` shadow 依赖与 `validate-on-migrate: false` 绕过。
- **write-great-skill 移除 Ship 阶段模型硬编码**：交付 subagent 不再指定 `model: sonnet` 与 `effort: high`，交由各 Agent runtime 默认配置或项目策略决定，避免跨多端运行时参数不兼容或与模型策略冲突。
- **spring-boot-best-practices 改用英文**：`SKILL.md`、`README.md`、`metadata.json`、`scripts/build.sh`、`rules/` 全部改写为精简英文并重新生成 `AGENTS.md`；保留目标项目的中文业务契约要求与示例字面量（Validation `message`、OpenAPI `@Schema` / `@Tag` / `@Operation`、`ErrorCode` 默认文案、枚举 `label`），`stack-module-readme` 移除对 `doc-writing-best-practices` 的重复交叉引述。
- **setup-rules Cursor 模型**：统一更新为 `grok-4.7[reasoning_effort=xhigh]`，同步其余 Agent、模型策略与校验 hook；CLI 模型标识更新为 `cursor-grok-4.7-xhigh`。

- **取消 Skill 评测**：删除所有 skill 的 `evals/` 目录与 `write-great-skill/references/eval-runs.md`；`write-great-skill` 移除 eval 规则与 Eval runs，五步流程保留，起草跳过 `skill-creator` 的 eval，验证只做静态检查；根 `CLAUDE.md` 以「不新增 `evals/`、不跑评测」取代 eval prompt 语言规则。
- **根 CLAUDE.md 改为引用 write-great-skill**：移除 Skill Evals 与通用流程步骤，只保留项目级补充：eval prompt 用中文、Ship 的 rebase 推送方式、Sync（`skillsw update` 与 `/setup-rules update`，并补充 `skills/<name>/` 被替换为符号链接时的恢复方法）；提交风格沿用 `setup-rules` Core 约定。
- **gsx 改名为 gsdspec**：目录与 `name` 改为 `gsdspec`，正文、references 中的命令示例与提示同步改为 `gsdspec --<mode>`；description 保留 `gsx` 触发词；`setup-rules` 的 GSD、DevOps 约定及 README 同步新名。
- **fspec、backport-prototype 改名**：`fspec` 更名为 `write-fspec`，`backport-prototype` 更名为 `backfill-prototype`；产物仍称 fspec，`products/fspec/` 路径与 `CURRENT.md` 的 `generator: fspec` 标记不变；`re-spec`、`setup-rules` 的 Matt、Superpowers、Design 约定及 README 同步改用新名；描述保留 `fspec`、`回补原型`、`backport` 触发词；backfill-prototype 正文动词统一为 backfill，并新增跳过项：`ui-ux-best-practices` 管辖的交互约定（二次确认等）不画进原型
- **setup-rules 允许模型调用**：移除 `disable-model-invocation`，description 改为同步约定或用户要求配置规则时触发、审阅 `CLAUDE.local.md` 时不触发，使 Skill Workflow 第 7 步可由模型自动执行 `/setup-rules update`；新增自然语言触发 `update` 的 eval。
- **product-spec 更名为 fspec 并精简**：目录改为 `products/fspec/`，只保留 `/fspec [<prototype>]` 一个入口（原型默认 `products/prototype/`），移除 check、export 与设计工具方言；按上个 V 提交以来的原型 diff 起草增量 V，前端回补并入同一 V，确认后只把该 V 增量合入 `CURRENT.md`，并把原型 CHANGELOG 的 `[Unreleased]` 切为同号的 `[V<n>]`（多产品线为 `[<Line> V<n>]`）；遇旧目录 `products/specs/` 先提议 `git mv` 迁移；evals 与 fixtures 重写。
- **ideate 构想文档链接改用参考链接**：模板中的文档链接、项目地址改为 `[文本][]`，文末按 HTML 注释分组定义（调研记录在前、URL 在后）；功能调研项新增「调研记录」行，校验引用与定义一一对应，并补充 evals。
- **product-spec 文档名称统一**：产品级文档统一称为“功能规格说明书”。
- **setup-rules Changelog 约定简化**：移除逐条记录位置与条目长度要求，保留重要变更使用中文。
- **self-improve 记录 Issue 改用 `no-pr` 标签**：无 PR 的复盘记录 Issue 标签由 `no-improvement` 改为 `no-pr`；去重改按 `rejected` 标签识别被拒的 Issue/PR。
- **github-pr-merge 拒绝时打 `rejected` 标签**：Reject 关闭 PR 及其关联 Issue 前均打上 `rejected` 标签（缺失则创建）。
- **self-improve 支持多 Agent Runtime 取证**：`transcript.py` 新增 `--runtime claude|codex|cursor|agy`，可读取 Codex、Cursor IDE / `cursor-agent`、Antigravity `agy` 会话的报错、纠正、skill 加载与成本；Cursor 无 Token 记录时标注 unavailable。
- **self-improve 只复盘当前会话**：移除 `--sessions`，弱信号门槛计入历史复盘 Issue 中未过门槛的同类观察；Superpowers/GSD 约定改为每次运行后都复盘，取消里程碑联合复盘。
- **setup-rules `.worktreeinclude` 注释**：写入的条目附单行英文注释，说明为何不含 `.claude/skills/`。
- **version-release 无参数自动推断级别**：按 `[Unreleased]`（为空则按提交）推断 `minor`/`patch`，`major` 须显式指定，执行前先请用户确认。

### Removed

- **setup-rules 移除静态 Ponytail 规则**：删除 `assets/conventions/ponytail.md`，从固定约定顺序与安装问答中移除，避免 `CLAUDE.local.md` 全量常驻消耗上下文；改由独立技能（`DietrichGebert/ponytail`）在各 SDD 流程的关键节点按需调用。

### Fixed

- **self-improve digest 按段统计 skill 开销**：`[skill-cost]`/`HEAVY-SKILL` 从每次 skill 调用记到下一个 skill 或本轮结束，同一轮的多个 skill 不再各自背上整轮开销而误报 HEAVY-SKILL。
- **self-improve 分段计费边界**：乱序时间戳不再重复累加耗时；同时点名多个 skill 时，实际调用或加载前的开销保持未归属。
- **setup-rules Core 约定 zsh 引号示例**：示例由 `'====='` 改为 `echo '====='`，对准实际出错的 echo 分隔符写法，避免规则在场仍报 `== not found`（#39）。
- **skillsw update 不再把源码目录换成 symlink**：`npx skills update` 不支持 `--agent`，会装进所有检测到的 agent 目录；本机有 `~/.openclaw` 时 OpenClaw 的项目目录即根 `skills/`，源码目录被替换为 symlink。`./skillsw update [<skills...>]` 改按 lock 来源走 `add --agent universal claude-code`，名字不在 lock 中即报错，`-g` 仍透传；`CLAUDE.md` 删去事后恢复说明。
- **self-improve digest 不再把后台任务通知计为用户提问**：Claude Code 的 `<task-notification>` 不再另起一轮，同一 skill 的开销不再被拆走，HEAVY-SKILL 判定恢复准确。
- **self-improve 轮次耗时**：digest 的 wall 不再把两轮之间等待用户的空闲算进上一轮，`HEAVY-SKILL` 按耗时判定恢复可信。
- **version-release 发布范围**：按构建关系统一发布成员版本，保留图外冻结原型、fixture 和 vendored 项目。

## [v0.10.0] - 2026-10-02

### Added

- **skillsw 包装脚本**：setup-rules 单独询问安装 `skillsw`，`./skillsw install [--agent …]` 按 `skills-lock.json` 恢复 skills，其余命令透传 `npx skills`。
- **github-pr-merge**：交互式评审 open PR，发布评审 comment，按用户选择 squash 合并或打回。
- **self-improve**：复盘会话提炼经验，经 Issue + PR 改进相关 skill。
- **version-release**：统一升级各模块版本，收起 `[Unreleased]` 并打 tag。
- **design-to-code restyle 模式**：原型只提供结构，按新风格重写 DESIGN.md 后还原。
- **design-to-code 视觉校验**：新增 `full`/`lite` 档位与 Verify 步骤，附 `visual-check.mjs` 截图比对。
- **design-to-code 可接线产出**：页面经 `src/api/` 取数、可用 mock 替身，并提供视觉冻结检查。
- **前端分流约定**：`setup-rules` 明确 design-to-code 之后的改动路径，plan 须通过视觉冻结检查。

### Changed

- **setup-rules Git tracking 默认忽略 skills**：只保留默认（忽略各 agent 目录的 `skills/` 子目录）与自定义，去掉全部跟踪、全部忽略。
- **已安装 skills 不再入库**：`.agents/skills/`、`.claude/skills/` 改为忽略，`npx skills add jinsyin/skills` 只列出本仓库自己的 skills；新 worktree 经 `.worktreeinclude` 复制。
- **setup-rules 排除 skills 时保留 lock**：Git tracking 忽略已安装 skills 时保留并暂存 `skills-lock.json`，配置 worktree 复制，Core 约定新增按 lock 恢复 skills 的命令。
- **self-improve 克隆内恢复流程 skills**：执行上游流程前先在克隆中 `./skillsw install`，不再依赖入库的安装副本。
- **self-improve 无改进也留档**：复盘无可改进项时仍提一个 `no-improvement` 记录 Issue（不提 PR）并立即附理由关闭。
- **github-pr-merge 评审 effort**：Reviewer 行的 effort 从 Claude Code 的 `$CLAUDE_EFFORT` 读取，不再写成 `unknown`。
- **self-improve 从克隆执行贡献流程**：上游 `CLAUDE.md` 点名的 skill 从克隆的 `.claude/skills/` 读取执行，不再因发起项目看不到而跳过。
- **self-improve 跟随上游自身规则**：安装副本与上游不一致时，后续步骤改按上游 `SKILL.md` 执行，避免旧副本漏掉 Issue 语言等规则。
- **github-pr-merge 评审记录**：Review/Re-review comment 标注 `Reviewer: <model>/<effort>`，并向用户简报核心问题与建议（Re-review 为结论）及 comment 完整链接。
- **self-improve 单次调用开销**：digest 为每次 skill 调用输出 Token、调用数、压缩次数、峰值上下文与子 Agent 数，开销类 Issue 按调用列表作证据。
- **superpowers 约定**：写计划时只定向读取路线图、规格章节、上游接口与相关代码，每份计划分派独立 subagent 起草，避免上下文溢出。
- **doc-to-md 补齐 eval fixtures 并校正精修范围**：新增全部评测样例文件，Office/EPUB 源按无法渲染处理，evals 改为斜杠命令触发。
- **doc-to-md 改写为英文**：SKILL.md 全文译为英文并精简重复说明，改为手动调用；行为不变。
- **ideate 改为手动调用并精简指令**：统一缺失值写法（`> 无` / `待定：`），规则单点定义，校验项可逐条核对。
- **self-improve Issue/PR 正文改用中文**：模板标题、字段键、表头、`model/effort` 与 Signal 保持英文；`--dry-run` 输出完整 Issue 正文；补齐 evals 与会话 fixtures。
- **已安装 Agent skills 纳入版本管理**：保存 skills、Claude 入口与安装锁文件，排除 Antigravity 安装入口。
- **setup-rules update 自动执行**：不再逐项确认，直接刷新已安装项，保留未识别段落，异常目标跳过并在报告中列出；补齐 evals。
- **github-pr-merge**：明确 fork PR 冲突与打回的处理、推送后刷新 merge SHA 校验，无 PR 时也执行收尾同步，并补齐 evals。
- **github-pr-merge 收尾同步本地**：处理完所有 PR 后，本地无新提交则 `pull --ff-only`，有新提交则 rebase 到远端默认分支后自动 push。
- **Codex sol Agent 模型配置**：`setup-rules` 的 `superpowers-fixer` 与 `superpowers-final-reviewer` 切换至 `gpt-6.1-sol`，保持 reasoning effort。
- **design-to-code 文案压缩**：精简 SKILL.md 正文、description 与 `design-md-mapping.md`，减少每次加载的 Token。
- **commit message 优先 caveman-commit**：`setup-rules` Core 约定提交信息在已安装时遵循 `caveman-commit` 规则，描述始终用中文。
- **github-pr-merge 文案压缩**：精简 SKILL.md 正文与 description，减少每次加载的 Token。
- **version-release 文案压缩**：精简 SKILL.md 正文与 description，减少每次加载的 Token。
- **version-release 完成标准更明确**：changelog 须覆盖自上个 tag 起所有面向用户的提交，无关的未提交改动原样保留并询问。
- **self-improve 完成标准更明确**：`--dry-run` 也会复盘自身并写入报告，各步补齐完成标准，description 更精简。
- **self-improve 文案压缩**：精简 SKILL.md 正文与 description，减少每次加载的 Token。
- **self-improve 重试信号去误报**：`digest` 的重复计数带上 Edit 内容与 Read 偏移，同一文件的多处修改不再被标为重试。
- **self-improve 复盘重度第三方 skill**：手动触发且 Token 或耗时占比 ≥25% 的第三方 skill，改进建议写入 `setup-rules` 约定并提 PR；修复无参数斜杠命令未被识别。
- **self-improve 区分常用与当前档位**：`transcript.py meta` 按 `model/effort` 成对统计，分别输出用得最多的 `most` 与最后一次的 `last`，改进运行取 `last`；Issue 模板 Context 同步。
- **design-to-code 结构以原型渲染为准**：隐藏区块不移植；`CURRENT.md` 与原型冲突时以原型和 DESIGN.md 为准，差异走 `product-spec add`。
- **CHANGELOG 条目精简**：`setup-rules` Core 约定要求每条单行，只写变更及其影响，省略实现细节。
- **self-improve 成本复盘**：分析 Token 与耗时热点以缩短流程，Issue/PR 按 skill 打标签。
- **self-improve 来源记录**：Issue 记录来源项目、Agent Runtime、会话与 model/effort。
- **setup-rules 接入 self-improve**：GSD 与 Superpowers 流程出现纠正或返工后显式调用。
- **Design 约定接入 self-improve**：`design-to-code` 完成并提交后调用 `self-improve`；Design 约定按三级标题归类。
- **Agent 模型配置**：Codex 切至 `gpt-5.6`，Cursor 切至 `grok-4.6`，Claude 子 Agent 改为 `sonnet/xhigh`。
- **setup-rules 接入 version-release**：CHANGELOG 规则移入 Core，发版统一走 `version-release`。
- **Spring Boot gauss 系 Flyway**：新增规则绕过 gauss 系拒绝的 `SET ROLE`。
- **技能重命名**：`product-spec-generate` 改回 `product-spec`。
- **前端基线扩容**：新增脚手架与样式文件拆分规则，图标选用 lucide-react。
- **design-to-code 事实来源**：明确技术栈、DESIGN.md、原型与交互规范各自的权威来源。
- **design-to-code 英文化**：正文改为英文，精简 description。

### Fixed

- **design-to-code、version-release 可被 skills CLI 识别**：修正 `description` 的 YAML 写法，`npx skills add jinsyin/skills` 不再跳过这两个 skill。
- **Claude 文件跟踪补齐**：移除 Claude 目录忽略规则，纳入 setup-rules update 的 Claude eval fixtures。
- **self-improve 发 PR 与同步更稳**：显式取默认分支、push 失败不再被吞、`gh pr create` 带 `--head`，同步改从本地 PR 分支取文件；不再默认派生子 Agent。

## [v0.9.0] - 2026-09-19

### Added

- **后台管理 UI/UX 规范**：新增 `ui-ux-best-practices` 技能，覆盖控制台布局密度、表格、筛选、分页、表单、弹层和敏感配置展示等规则。
- **Agent 适配与敏感文件保护**：`setup-rules` 补充多平台 Agent 资源适配、交互式安装流程和敏感文件访问限制。

### Changed

- **技能重命名**：将 `to-raw-requirements` 重命名为 `ideate`，将 `product-spec` 重命名为 `product-spec-generate`，并同步更新产物路径、目录和仓库文档引用。
- **文档转换技能重命名**：将 `to-md` 重命名为 `doc-to-md`，同步更新技能定义、评测元数据和脚本标识。
- **规则库整理**：整合前端与后台 UI/UX 规则，移除重复内容，精炼技能描述和规则编译脚本。
- **setup-rules Git 跟踪提示**：补充 Antigravity `.agent` 目录的提交选择说明。
- **BREAKING**：旧技能名 `to-raw-requirements`、`product-spec`、`to-md` 需分别迁移到 `ideate`、`product-spec-generate`、`doc-to-md`。

### Fixed

- **规则资源一致性**：修正重命名后的路径、入口和规则引用，避免技能清单与实际目录不一致。

## [v0.8.0] - 2026-09-07

### Changed

- **技能重命名**：将原 `rule-setup` 技能重命名为 `setup-rules`，同步更新技能清单、文档与定义。
- **规范与流程优化**：强化中文注释要求，规范 Superpowers 执行阶段闭环流程；将约定片段统一收拢至 `conventions/` 目录并精炼 Core 规范。

### Removed

- **移除 Claude Code Plugin 打包**：移除 `plugins/gsx` 与 `plugins/sdd` 打包目录及 `.claude-plugin/marketplace.json` 清单，简化为纯 Skills 资源库。

## [v0.7.0] - 2026-09-02

### Added

- **Superpowers 多平台子代理预设**：新增支持 Claude、Codex、Cursor 三个平台的 Superpowers 专属子代理配置资产（`superpowers-implementer`、`superpowers-task-reviewer`、`superpowers-re-reviewer`、`superpowers-fixer`、`superpowers-final-reviewer`）。
- **Cursor 通用子代理与模型策略**：新增 Cursor 通用 Agent（`general-purpose`）配置预设，以及 Cursor 子代理模型强制策略与 Hook（`enforce-subagent-model.sh`、`subagent-model-policy.mdc`）。
- **Matt 约定片段**：新增 Matt Pocock 技能风格的工作流约定片段（`matt.md`）。

### Changed

- **`rule-setup` 结构重构与约定精炼**：重构工作流片段组织结构（统一归入 `workflows/` 目录），精炼 Core 核心约定，优化 Worktree 分支收尾流程及路径引用规范。
- **版本统一升级**：`gsx`、`sdd` plugin 与 marketplace 版本统一升级至 `0.7.0`。

### Removed

- **移除 `spec-setup` 与 `spec-triage` skill**：清理两个废弃 skill 及其在 `sdd` plugin 和文档中的对应入口。

## [v0.6.0] - 2026-08-27

### Changed

- **`rule-setup` 技能重命名**：将原 `claude-local` 技能重命名为 `rule-setup`，同步更新 `sdd` plugin 的入口、符号链接和文档引用；功能与产物路径保持不变。
- **版本统一升级**：`gsx`、`sdd` plugin 与 marketplace 版本统一升级至 `0.6.0`。

## [v0.5.0] - 2026-08-24

### Added

- **`claude-local` 约定安装 Skill**：安装组装式的 Agent 约定规范至项目的 `CLAUDE.local.md` 及 `AGENTS.md` 入口文件，提供 Core（中文回复、安全防护、Git 垂直特性提交规范）、GSD 工作流偏好与 Superpowers 工作流规范，支持交互式选择与非破坏性合并。

### Changed

- **SDD 工具包更新**：`sdd` plugin 现包含 `claude-local` 技能，进一步完善规范驱动开发全流程工具链。
- **`.gitignore` 规则整理**：分类补充 Agent 运行目录、本地配置、系统与编辑器缓存等忽略规则。
- **仓库约定入口**：初始化 `AGENTS.md` 与 `CLAUDE.md`，并接入 `CLAUDE.local.md`。

## [v0.4.0] - 2026-08-20

### Added

- **`stack-module-readme` 模块说明规范**：Spring Boot 后端规范与前端 UI 规范新增模块 README 要求，定义项目根目录与子模块/子包的说明文档标准结构。
- **`stack-auth-framework` 鉴权框架选型规范**：新增 Spring Security 与 Sa-Token 按项目规模二选一评估规则（基础设施/认证中心/中大型系统选 Spring Security，后台管理/单体/中小项目选 Sa-Token）。

### Changed

- **声明式鉴权规范重构**：`layer-controller-auth-annotations` 改为框架无关模式，补充两套框架对照表、显式放行规则及静默失效陷阱说明。
- **GSX Thin Front-Door 与规范脚手架联动**：更新 `gsx-discuss-phase`、`gsx-plan-phase`、`gsx-debug`、`gsx-uat-planfix`、`gsx-vrf-review` 与 `spec-setup/guards.md` 中对应的鉴权框架校验规则。

## [v0.3.0] - 2026-08-13

### Added

- **`to-raw-requirements` 原始需求整理 Skill**：将口述、聊天记录与上下文方案映射为固定四段结构，逐项确认缺失、歧义和冲突后保存到 `docs/requirements/raw.md`。

### Changed

- **SDD 链路前移**：`sdd` plugin 现覆盖「原始需求 → 工程规范 → 产品功能规范 → 设计 → 代码」，版本升级至 0.3.0。

## [v0.2.0] - 2026-08-13

### Added

- **`spec-setup` 规范脚手架 Skill**：支持从零访谈确定新项目架构形态（支持一仓多形态），从既有 `*-best-practices` 继承栈与规范，固化已裁决规则并显式留白，与 `spec-triage` 彻底解耦。

### Changed

- **Spring Boot 最佳实践演进**：沉淀多形态部署迁移分层规则，修正 overlay 分叉判据并补充迁移不可变规则。
- **SDD 与 GSD 工作流解耦**：解耦 SDD 规则集及 `spec-triage` 对 GSD 工作流的强绑定，通用化高频文档与产物路径判定。
- **Marketplace 清简**：移除全量合集 `jinsyin-skills` plugin，只保留 `gsx` 与 `sdd` 两个独立 plugin，marketplace 名称统一简化为 `jinsyin`。

### Fixed

- 移除 Skill 规则文档中的硬编码本地路径。

## [v0.1.0] - 2026-08-11

### Added

- **Claude Code Marketplace & Plugins**：初始化 `jinsyin` marketplace 清单，提供 `gsx` 与 `sdd` 插件包。
- **SDD 最佳实践规则集**：`frontend-ui-best-practices`、`spring-boot-best-practices`、`devops-best-practices`、`doc-writing-best-practices`。
- **spec-triage**：规范分诊与漂移检测。
- **product-spec**：产品功能规范管理。
- **design-to-code**：高保真原型/设计稿还原为生产级代码。
- **GSX Thin Front-Door (20 个 skills)**：包含 `gsx-*` 全套技能，包裹 GSD 命令并接入 Context7 文档核对校验门禁。
- **通用工具**：`doc-to-md` Markdown 内容转换技能。

[Unreleased]: https://github.com/JinsYin/skills/compare/v1.0.0...HEAD
[v1.0.0]: https://github.com/JinsYin/skills/compare/v0.10.0...v1.0.0
[v0.10.0]: https://github.com/JinsYin/skills/compare/v0.9.0...v0.10.0
[v0.9.0]: https://github.com/JinsYin/skills/compare/v0.8.0...v0.9.0
[v0.8.0]: https://github.com/JinsYin/skills/compare/v0.7.0...v0.8.0
[v0.7.0]: https://github.com/JinsYin/skills/compare/v0.6.0...v0.7.0
[v0.6.0]: https://github.com/JinsYin/skills/compare/v0.5.0...v0.6.0
[v0.5.0]: https://github.com/JinsYin/skills/compare/v0.4.0...v0.5.0
[v0.4.0]: https://github.com/JinsYin/skills/compare/v0.3.0...v0.4.0
[v0.3.0]: https://github.com/JinsYin/skills/compare/v0.2.0...v0.3.0
[v0.2.0]: https://github.com/JinsYin/skills/compare/v0.1.0...v0.2.0
[v0.1.0]: https://github.com/JinsYin/skills/releases/tag/v0.1.0
