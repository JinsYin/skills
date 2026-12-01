# Agent Skills

自定义 Agent Skills 。

## 安装

```bash
npx skills@latest add jinsyin/skills
```

## Skills

| Skill | 说明 |
| --- | --- |
| `frontend-ui-best-practices` | 前端技术栈、项目结构与文档规范 |
| `ui-ux-best-practices` | 后台管理界面 UI/UX 规范 |
| `devops-best-practices` | DevOps 运维规范 |
| `security-scan-remediation` | 上线前代码与网站安全扫描分诊、分层加固与运维移交 |
| `doc-style` | 文档编写规范 |
| `spring-boot-best-practices` | Spring Boot 开发规范 |
| `setup-rules` | 安装 Agent 约定与适配器配置 |
| `ideate` | 澄清产品想法并整理为方案文档 |
| `doc-to-md` | 将文档转换为 Markdown |
| `backfill-prototype` | 将已上线前端回补到产品原型 |
| `write-fspec` | 按原型维护版本化的功能规格说明书 |
| `re-spec` | 依据功能规格说明书修订需求 spec |
| `design-to-code` | 按设计系统与原型实现 React 界面 |
| `version-release` | 统一多模块版本、更新日志与本地发版 |
| `gsdspec` | GSD 工作流入口与项目校验 |
| `addyspec` | 以子命令运行 addyosmani/agent-skills 的 command |
| `write-great-skill` | 编写与修改 Skill 的工作流与省 token 方案（不做评测） |
| `self-improve` | 复盘会话并改进相关技能 |
| `github-pr-merge` | 交互式评审并 squash 合并 PR，关闭关联 Issue |

## 目录

```
.
├── skills/       # 自定义技能资源库（唯一事实来源）
├── .github/      # Issue / PR 模板（`self-improve` 据此提交改进）
├── CHANGELOG.md  # 版本变更日志
└── LICENSE       # MIT 开源协议
```

## LICENSE

本项目采用 [MIT License](LICENSE) 协议开源。
