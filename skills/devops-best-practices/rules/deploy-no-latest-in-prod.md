---
title: Pin deterministic image tags in production; never use latest
impact: HIGH
impactDescription: latest makes the running version unknowable and breaks rollback targeting
tags: deploy, k8s, image-tag, release
---

## Pin deterministic image tags in production; never use latest

`latest` depends on whatever sits in registry at pull time. Applying same manifest twice pulls different images with zero Git diff — postmortems cannot identify running commit, and `kubectl rollout undo` reverts manifest while pulling same `latest` image.

| Environment | Tag | Reason |
|---|---|---|
| Local / dev | `latest` OK | Tracks head; cheap rebuild |
| Test / staging | `latest` OK | CI targets newest build |
| **Production** | **Deterministic version required** | Traceable, rollback-safe |

Pair deterministic prod tags with `imagePullPolicy: IfNotPresent` (immutable tags skip redundant pulls). Set `imagePullPolicy: Always` on `latest` envs so stale node caches never serve old builds.

Derive manifest tags from CI tag strategy (`ci-tag-strategy-single-source`), never separate manual convention.
