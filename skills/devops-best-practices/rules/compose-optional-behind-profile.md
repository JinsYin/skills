---
title: Put optional and backup services behind profiles so they stay off by default
impact: HIGH
impactDescription: Optional services running by default steal ports and memory and mislead newcomers about required architecture
tags: compose, docker-compose, profile
---

## Put optional and backup services behind profiles so they stay off by default

`docker compose up -d` starts **only services required to run project**. Backup DBs, optional middleware, and debug tools started by default conflict on ports, burn memory, and look mandatory to newcomers.

```yaml
services:
  opengauss:            # default DB: no profiles -> starts with zero extra flags
    image: enmotech/opengauss-lite:5.0.3

  mysql:                # backup DB: starts only when explicitly requested
    profiles: [mysql]
    image: mysql:5.7
```

```bash
docker compose up -d                    # default stack only
docker compose --profile mysql up -d    # opt into backup DB
```

**Document default vs. profiled services in top-of-file comment** so readers see full picture without scanning scattered `profiles`. Keep README startup commands aligned with default set.
