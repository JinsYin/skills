---
title: Parameterize base image prefix with a global ARG
impact: HIGH
impactDescription: Hardcoding a registry breaks pulls either locally or in CI
tags: image, dockerfile, registry, arg
---

## Parameterize base image prefix with a global ARG

Local dev machines and CI runners use **different registries**: local hits public mirror, CI hits internal registry with no internet. Hardcoding registry in `FROM` breaks pulls on one side.

`ARG` before first `FROM` = **global ARG** visible to every `FROM`; `ARG` after `FROM` scopes only to that stage.

**Include trailing slash in prefix, never hardcode `/library/` in `FROM`**: public mirrors use `m.daocloud.io/docker.io/library/`, internal SWR / Harbor use `registry.internal/lib/` (different path depth). Direct `${BASE_REGISTRY}image:tag` switches cleanly; never copy `docker-compose.yml` bare-hostname style (see `compose-parameterize-env`).

**Wrong (air-gapped CI runner cannot reach Docker Hub; build fails):**

```dockerfile
FROM maven:3.9.9-eclipse-temurin-21 AS builder
FROM eclipse-temurin:21-jre AS runner
```

**Right (local default, CI overrides via `--build-arg`):**

```dockerfile
# Global ARG: must be declared before the first FROM
ARG BASE_REGISTRY=m.daocloud.io/docker.io/library/

FROM ${BASE_REGISTRY}maven:3.9.9-eclipse-temurin-21 AS builder
FROM ${BASE_REGISTRY}eclipse-temurin:21-jre AS runner
```

```bash
docker build --build-arg BASE_REGISTRY=registry.internal/lib/ .
```

**Exception:** Images publishing native multi-arch manifests only on one registry (mirrors serve wrong arch) → pull direct and comment why inline.
