---
title: Run build and deploy steps inside pinned container images, never on host tools
impact: HIGH
impactDescription: Relying on CI runner host tools lets node swaps or upgrades silently change build outputs
tags: ci, pipeline, reproducibility
---

## Run build and deploy steps inside pinned container images, never on host tools

Calling runner-host `mvn` or `node` ties outputs to host state; adding, upgrading, or swapping runners silently alters artifacts without error.

Pin explicit container image on every build/deploy step to **at least minor version (prefer patch)**:

```yaml
- name: deploy-sdk
  image: maven:3.9.9-eclipse-temurin-21     # never maven:latest
  commands:
    - mvn deploy
```

Align tool versions across pipeline steps (never build on `temurin-21`, run on `temurin-17`) and with local dev (Node 24 in CI vs Node 20 locally changes native prebuilds even under `pnpm install --frozen-lockfile`).

**Air-gapped / internal CI step tool images:** Transfer tool images (`plugins/kaniko`, `alpine/k8s`) for target arch via offline relay (`docker pull --platform <arch>` -> `docker save` -> transfer -> `docker load` -> `docker tag` -> `docker push`), preserving upstream `<namespace>/<repo>` path (`registry.example.com/lib/plugins/kaniko:1.13.7`, `registry.example.com/lib/alpine/k8s:1.28.15`).

**Step image visibility & Runner pull auth:** Drone plugin `settings.username`/`password` auth only in-container app pushes/pulls, not Runner host pulling step `image:`. New private-registry repos default private — set public in console (or configure `image_pull_secrets` / Runner host login), else step fails with `denied: You may not login yet`.
