---
title: Make examples copy-ready without dummy placeholders
impact: HIGH
impactDescription: Examples readers must fill in themselves get copied wrong in their environment
tags: content, example
---

## Make examples copy-ready without dummy placeholders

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
