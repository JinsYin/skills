---
title: Match securityContext UID/GID to the user created in the image
impact: CRITICAL
impactDescription: Mismatched UIDs cause mounted volumes chowned by fsGroup to reject writes from the process
tags: deploy, k8s, security, uid
---

## Match securityContext UID/GID to the user created in the image

`runAsUser` runs process with raw numeric ID without verifying existence in image. Image UID 1001 vs manifest 1000 runs as **non-existent user**: `whoami` fails, `$HOME` missing, username-based permission checks break.

On mounted volumes, `fsGroup` chowns volume to configured GID; mismatched process GID loses write access to its own data dir.

**Right (matching UID across Dockerfile and manifest, annotated inline):**

```yaml
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000     # matches useradd -u 1000 in Dockerfile
    runAsGroup: 1000
    # Omit fsGroup when no PVC is mounted — recursive chown is expensive on large volumes
```

`runAsNonRoot: true` is mandatory safety net: if image omits `USER`, Pod refuses start instead of silently running root.
