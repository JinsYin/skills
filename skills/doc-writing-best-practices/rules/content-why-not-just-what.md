---
title: Explain why, not just what
impact: HIGH
impactDescription: How-only docs leave readers unable to tell whether a rule still applies when context changes
tags: content, rationale
---

## Explain why, not just what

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
