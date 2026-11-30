---
title: Declare platform only when an image lacks a native architecture variant
impact: MEDIUM
impactDescription: Redundant platform declarations force slow QEMU emulation and subtle compatibility bugs
tags: compose, docker-compose, platform, arm64
---

## Declare platform only when an image lacks a native architecture variant

`platform: linux/amd64` forces QEMU emulation on ARM hosts — slowing I/O- and CPU-heavy services like DBs severalfold with subtle compatibility bugs.

**Verify no native variant exists before adding `platform`:**

```bash
docker manifest inspect <image>:<tag> | grep architecture
```

Omit `platform` if `arm64` exists. When genuinely needed, comment **why** inline so maintainers know when override can be dropped:

```yaml
  mysql:
    image: mysql:5.7
    platform: linux/amd64   # official 5.7 image has no arm64 variant; required on Apple Silicon
```

Never set `platform` across whole compose file — drags native-capable services into emulation too.
