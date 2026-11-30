---
title: Derive CI push tags and deployment manifest tags from one strategy
impact: HIGH
impactDescription: Separate tag conventions cause green builds and green deploys that still run the previous image
tags: ci, deploy, image-tag, release
---

## Derive CI push tags and deployment manifest tags from one strategy

CI chooses pushed tag; deployment manifests choose pulled tag. Both must follow one rule, else "build green, deploy green, old image running" — hardest failure class because every check stays green.

State rule in one line, enforce on both sides:

> Push to main branch -> `latest` (staging consumes); Git tag -> version number (prod consumes).

```yaml
# CI side
DOCKER_TAG: &DOCKER_TAG ${DRONE_TAG:-latest}
```

```yaml
# Deploy side (staging overlay)
images:
  - name: registry.internal/org/app
    newTag: latest            # matches CI: push writes latest

# Production overlay
images:
  - name: registry.internal/org/app
    newTag: 1.4.2             # matches CI: Git tag writes version
```

**Bump prod version tags via single release script**, never by hand across multiple files — missing one service becomes near-certain. Update Kustomize and Helm tracks together and document coupling.
