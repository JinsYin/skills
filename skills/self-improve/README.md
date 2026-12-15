# self-improve

> **会话复盘与 skill 自进化**（self-evolving / RSI 反馈循环）

- **仅显式调用，不自动触发**：由用户手动执行，或在外部工作流约定中明确触发；`SKILL.md` 本身保持工作流中立、不耦合具体框架；
- 从当前会话中找出失败、用户纠正、绕路、重复问题，以及耗 Token、耗时过长的轮次与子 Agent，按「强信号 1 次、弱信号 ≥2 次（含历史复盘 Issue 中未过门槛的同类观察）」门槛提炼可复用经验，对照 `jinsyin/skills` 最新版做根因分析，以最小且精炼的修改改进已加载的 skill（含删减、合并无效步骤以缩短流程）或新建 skill；
- **无需交互审批，PR 即人工审阅门控**：通过本机安装并配置的 `gh` CLI 与 `.github/` 模板（`.github/ISSUE_TEMPLATE/skill-improvement.md`、`.github/pull_request_template.md`），先检索同类 Issue/PR 去重并核对上游最新版是否已覆盖，再为每个 skill 自动建 Issue（包含出处、证据示例、未生效约束/规则、出错环节、根因与解决方案的复盘报告）并向 `jinsyin/skills` 发起关联 PR，由人工合并；正文用中文撰写，模板骨架（标题、字段键、表头、`model/effort`、Signal）保持英文；
- 对手动触发且重度调用（Token 或耗时占全会话 ≥25%）的第三方 skill，复盘其调用细节，把驾驭它的规则写入 `setup-rules` 对应约定（无则新建），并入 `setup-rules` 的 Issue + PR；
- 没有经验过门槛时不提 PR，仍提一个打 `no-pr` label 的 Issue 记录复盘情况，并立即附理由关闭；
- 随后复盘本次运行对 `self-improve` 自身做同样的改进（自我改进）；最后询问是否同步到当前项目的已安装副本；
- `--dry-run` 只出报告，不创建 Issue 或 PR。

`SKILL.md` 采用精炼英文编写以控制长上下文会话中的 Token 消耗；同时由 `scripts/transcript.py` 流式解析当前 Agent Runtime 的会话记录（Claude Code、Codex、Cursor IDE / `cursor-agent`、Antigravity `agy`，适配器见 `scripts/runtimes/`；Cursor 不记录 Token，成本行标为 unavailable），输出精简的信号摘要（纠正候选、报错、拒绝、重试、skill 加载路径、主/子 Agent 的 Token 与耗时热点、单次调用的开销（Token、调用数、压缩次数、峰值上下文、子 Agent 数）、按 skill 聚合的开销及触发方式），避免把原始 transcript 灌进上下文。

## 参考

- [mattpocock/skills · retro](https://github.com/mattpocock/skills/blob/main/skills/engineering/retro/SKILL.md) - 按改进类别复盘会话并按严重度呈现候选项，强调用自动化检查捕获机械规则
- [zhaono1/agent-playbook · self-improving-agent](https://github.com/zhaono1/agent-playbook/blob/main/skills/self-improving-agent/SKILL.md) - 只沉淀面向未来行为的可复用经验，重复次数不等于正确性
- [eai-org/agent-toolkit · self-improve](https://github.com/eai-org/agent-toolkit/blob/main/skills/self-improve/SKILL.md) - 规则已存在却未生效时修「为什么没生效」，而非重复加规则
- [Dwsy/agent · improve-skill](https://github.com/Dwsy/agent/blob/main/skills/improve-skill/SKILL.md) - 定位并解析会话 transcript，在全新上下文中分析以避免自我合理化
- [giannimassi/agent-retro](https://github.com/giannimassi/agent-retro) - 逐行流式读取 JSONL 保留完整会话脉络，产出可直接落地的修改文本
- [anthropics/claude-plugins-official · session-report](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/session-report/skills/session-report/SKILL.md) - 基于阈值的异常信号与输出体积上限
- [cobusgreyling/loop-engineering](https://github.com/cobusgreyling/loop-engineering) - 分级信任的自主回路，人必须审阅回路产出
- [Carlo1911/skill-evolution](https://github.com/Carlo1911/skill-evolution/blob/main/SKILL.md) - 信号分类、单次增长上限、分析与应用分离
- [borghei/Claude-Skills · self-improving-agent](https://github.com/borghei/Claude-Skills/blob/main/engineering/self-improving-agent/SKILL.md) - 最少出现次数的晋升门槛与经验去向分类

## 设计背景

最初构想源于在日常多阶段开发工作流中建立 **self-evolving / RSI / feedback loop** 闭环：

- **典型使用场景**：在 GSD 工作流环节（如 `gsd-spec-phase`、`gsd-discuss-phase`、`gsd-plan-phase`、`gsd-execute-phase`、`gsd-code-review`、`gsd-debug` 等）、Superpowers 工作流环节（如 `brainstorming`、`writing-plans`、`executing-plans`、`subagent-driven-development` 等）等各类工作环节结束后复盘会话，从失败、用户纠正、绕路与重复问题中提炼经验，对已加载的本仓 skills 提出最小化可复用改进，或沉淀为新 skill；
- **解耦触发**：不在会话中自动调用，而是由用户在 GSD、Superpowers 等相关约定中明确触发或手动调用，因此 `SKILL.md` 本身不提及 GSD 与 Superpowers；
- **自主提单 + 人工合入**：借助本机配置好的 `gh` 自动向 `https://github.com/jinsyin/skills` 建 Issue（配套仓库 GitHub Issue 模板，写明理由、示例、未生效约束/规则、出错环节与解决方案）并按 Issue ID 发起 PR；发起前先查重并核对上游最新 skill，生成过程免审批，暂由人工负责 PR 合并；
- **本地同步与省 Token**：结束时询问是否同步更新当前项目已加载的本仓 skills；由于复盘常发生在长上下文会话末尾，skill 本身使用精炼英文并控制上下文占用（必要时配合摘要脚本或 subagent 隔离分析）。
