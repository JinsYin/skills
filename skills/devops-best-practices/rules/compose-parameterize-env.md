---
title: "Parameterize tags, host ports, and registry mirror with defaults and .env.example; ban :?"
impact: MEDIUM
impactDescription: "Hardcoded ports block hosts with port conflicts; :? aborts startup when .env is absent"
tags: compose, docker-compose, env, portability
---

## Parameterize tags, host ports, and registry mirror with defaults and .env.example; ban `:?`

Dev machines vary in occupied host ports, registry mirrors, and test DB versions. Handling these by editing tracked `docker-compose.yml` creates dirty worktrees and accidental commits.

```yaml
services:
  opengauss:
    image: ${OPENGAUSS_REGISTRY:-docker.io}/enmotech/opengauss-lite:${OPENGAUSS_IMAGE_TAG:-5.0.3}
    ports:
      # Override OPENGAUSS_HOST_PORT=5433 in .env if host 5432 is busy
      - "${OPENGAUSS_HOST_PORT:-5432}:5432"
```

Local openGauss: use multi-arch `enmotech/opengauss-lite` (avoids MOT NUMA crash on non-NUMA VMs like Apple Silicon/OrbStack, needs no `privileged`); default registry to `docker.io` because `docker.m.daocloud.io` allowlist rejects `opengauss/*` and `enmotech/opengauss-lite`.

Four rules:

- **Always provide defaults (`${VAR:-default}`); ban `${VAR:?error}` / `${VAR?error}`:** Fresh clones boot zero-config (`${DOCKER_REGISTRY_MIRROR:-docker.m.daocloud.io}` for mirrored images; per-service `${<SVC>_REGISTRY:-docker.io}` when mirror allowlist rejects namespace, e.g. `enmotech/opengauss-lite`). `?` aborts startup when `.env` missing.
- **Keep distinct from Dockerfile `BASE_REGISTRY`:** Compose mixes `library/` and third-party namespaces → bare hostname (`DOCKER_REGISTRY_MIRROR`); Dockerfile needs trailing-slash prefix (`BASE_REGISTRY`, `image-base-registry-arg`). Distinct names avoid `.env` collisions.
- **Gitignore `.env`, commit `.env.example`:** List every overridable var with comments in `.env.example`.
- **Parameterize host ports only, never container ports:** Container port changes cascade through healthchecks and service URLs.

**Wrong (`?` fails startup when `.env` missing):**

```yaml
services:
  postgres:
    image: ${DOCKER_REGISTRY_MIRROR:?err}/library/postgres:${POSTGRES_TAG:?err}
    ports:
      - "${POSTGRES_HOST_PORT:?PORT must be set}:5432"
```

**Right (safe out-of-the-box defaults):**

```yaml
services:
  postgres:
    image: ${DOCKER_REGISTRY_MIRROR:-docker.m.daocloud.io}/library/postgres:${POSTGRES_TAG:-16}
    ports:
      - "${POSTGRES_HOST_PORT:-5432}:5432"
```

Parameterize **env differences only**, never service names or network topology.
