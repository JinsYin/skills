---
title: Set timezone explicitly using built-in tzdata images with zero OS package downloads
impact: HIGH
impactDescription: Default UTC causes timestamp and schedule drift; blind apk installs time out in air-gapped CI
tags: image, dockerfile, timezone, offline-ci
---

## Set timezone explicitly using built-in tzdata images with zero OS package downloads

Containers default to UTC regardless of host timezone, shifting log timestamps, cron schedules, and day-boundary logic.

**Prefer zero OS downloads:** Air-gapped CI rarely reaches public `dl-cdn.alpinelinux.org`. Pick base image with built-in `tzdata` (glibc slim like `node:24-bookworm-slim` or `eclipse-temurin`, or pre-baked `nginx:1.27-alpine`), set `ENV TZ=Asia/Shanghai`, assert zoneinfo file exists, link `/etc/localtime` — zero build-time `apk`/`apt` downloads.

```dockerfile
# Preferred (glibc slim or tzdata-preinstalled alpine; zero build-time OS downloads)
ENV TZ=Asia/Shanghai
RUN [ -f /usr/share/zoneinfo/Asia/Shanghai ] \
 && ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime
```

Run `apk add --no-cache tzdata` (via mirror) only when base lacks `/usr/share/zoneinfo/Asia/Shanghai` **and** CI reaches public internet or verified internal OS mirror. Without internal OS mirror, never pass empty `ALPINE_MIRROR` falling back to public repos (60s timeouts or `TLS: unspecified error`), never re-run `apk add` on pre-baked images.

**JVM note:** JVM reads `TZ`, but `-Duser.timezone` in `JAVA_OPTS` wins. Keep both identical when set, or container logs and business timestamps silently diverge.
