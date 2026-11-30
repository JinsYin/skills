---
title: Add healthchecks to dependency services and size start_period for cold init
impact: HIGH
impactDescription: Without healthchecks, apps connect before dependencies are ready and surface misleading app errors
tags: compose, docker-compose, healthcheck
---

## Add healthchecks to dependency services and size start_period for cold init

Started container != ready service. Databases take tens of seconds after boot to accept queries; early app connections hit connection refused or auth errors — **blaming app when root cause is dependency**.

Failures during `start_period` do **not** count toward `retries`. Cold first-time init (DB/table creation, seed data) runs an order of magnitude slower than restarts — size `start_period` for cold path.

```yaml
healthcheck:
  # Probe real serviceability, not just TCP port binding
  test: ["CMD-SHELL", "gsql -U app -d app -c 'SELECT 1;' -h 127.0.0.1 || exit 1"]
  interval: 10s
  timeout: 10s
  retries: 15
  start_period: 90s     # sized for cold first-time database init
```

**Probe real readiness:** `nc -z localhost 5432` checks listening port only; recovering DB listens while rejecting queries. Run real query.

Consume healthcheck in dependents via `depends_on` + `condition: service_healthy`; otherwise check is decorative.
