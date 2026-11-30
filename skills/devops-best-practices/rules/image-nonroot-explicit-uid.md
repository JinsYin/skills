---
title: Run non-root with an explicit numeric UID and GID
impact: CRITICAL
impactDescription: Implicit system UIDs mismatch K8s securityContext and break write access on mounted volumes
tags: image, dockerfile, security, uid
---

## Run non-root with an explicit numeric UID and GID

Root containers grant host privilege on escape. Creating user alone is not enough — **pin numeric UID/GID explicitly to match deployment manifest**.

`useradd -r` assigns arbitrary system UID (100–999); K8s `runAsUser: 1000` / `fsGroup: 1000` expects 1000. Mismatch lets `fsGroup` chown mounted volumes away from process — failing with "permission denied" while root cause hides in Dockerfile.

**Base-image pitfalls:**
- Ubuntu 24.04 (`noble`, incl. `eclipse-temurin:21-jre`) pre-creates `ubuntu` at UID/GID `1000`; `groupadd -g 1000` exits 4 unless removed first.
- Official `node:*` ships `node(1000:1000)`; reuse and assert `[ "$(id -u node)" = "1000" ] && [ "$(id -g node)" = "1000" ]` at build time.
- Alpine uses `addgroup -g 1000 -S app && adduser -u 1000 -G app -S -H -s /sbin/nologin app` (no `groupadd`/`useradd`).

**Wrong (unpredictable system UID):**

```dockerfile
RUN useradd -r -s /usr/sbin/nologin app
USER app
```

**Right (free UID 1000 if occupied, pin 1000:1000, switch by numeric UID:GID):**

```dockerfile
# userdel is a harmless no-op on non-Ubuntu base images
RUN userdel -r ubuntu 2>/dev/null || true \
 && groupadd -g 1000 app \
 && useradd -u 1000 -g 1000 -m -s /usr/sbin/nologin app

COPY --chown=1000:1000 --from=builder /build/target/app.jar app.jar
# Use numeric UID:GID, not username: K8s runAsNonRoot: true without runAsUser requires numeric UID or fails with CreateContainerConfigError
USER 1000:1000
```

**Non-root Nginx:** listen on unprivileged port (e.g., `8080`), put `pid` and temp dirs under `/tmp`, set `port_in_redirect off; absolute_redirect off;` so 301 redirects behind Ingress never leak `:8080`.

Align deployment manifest (`deploy-securitycontext-match-image`).
