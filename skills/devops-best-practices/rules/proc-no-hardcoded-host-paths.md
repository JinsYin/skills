---
title: Inherit the launching shell environment; omit machine-local paths
impact: MEDIUM
impactDescription: Hardcoded paths like JAVA_HOME break on other machines in a Git-tracked file
tags: proc, process-compose, portability
---

## Inherit the launching shell environment; omit machine-local paths

`process-compose.yml` is Git-tracked and shared. Hardcoding `JAVA_HOME: ${HOME}/.sdkman/candidates/java/21.0.1` breaks other installers/patch versions and invites accidental commits of local edits.

`process-compose` inherits launching shell env; leave toolchain version selection to shell (`sdkman`, `nvm`, `asdf`, `direnv`).

**Wrong:**

```yaml
processes:
  app:
    environment:
      - "JAVA_HOME=${HOME}/.sdkman/candidates/java/21.0.5-tem"
```

**Right (state version requirement in header comment; enforce via guard process if needed):**

```yaml
# JDK note: backend requires JDK 21. process-compose inherits the launching shell env;
# ensure JDK 21 is active before running `process-compose -u .process-compose.sock up -D`.
# Never hardcode JAVA_HOME so this file stays portable across machines and installers.
```

Use `environment` only for **machine-independent constants** (feature flags, fixed local weak passwords, mock credentials). Test every line: **does this hold on another machine?**
