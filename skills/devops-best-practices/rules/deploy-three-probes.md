---
title: Separate the three probes; cover slow startup with startupProbe instead of raising initialDelaySeconds
impact: CRITICAL
impactDescription: Raising livenessProbe.initialDelaySeconds for slow startup delays runtime failure detection equally
tags: deploy, k8s, probe, health
---

## Separate the three probes; cover slow startup with startupProbe instead of raising initialDelaySeconds

Three probes hold distinct roles and cannot substitute for each other:

| Probe | On failure | Guards against |
|---|---|---|
| `startupProbe` | Restarts container | Slow startup; pauses liveness & readiness until pass |
| `livenessProbe` | Restarts container | Deadlocked or wedged process |
| `readinessProbe` | Removes from Service endpoints | Temporarily unable to serve (deps unready, warmup) |

Raising `livenessProbe.initialDelaySeconds` above 120s for slow-starting JVM/Node apps delays **runtime hang detection by 120s too**. Cover startup window with `startupProbe` alone so liveness runs on short period once booted.

**Wrong (startup delay weakens runtime detection):**

```yaml
livenessProbe:
  httpGet: { path: /actuator/health/liveness, port: 8080 }
  initialDelaySeconds: 180
  periodSeconds: 15
```

**Right (startup budget = `failureThreshold * periodSeconds` = 300s):**

```yaml
startupProbe:
  httpGet: { path: /actuator/health/liveness, port: 8080 }
  initialDelaySeconds: 10
  periodSeconds: 10
  failureThreshold: 30

livenessProbe:
  httpGet: { path: /actuator/health/liveness, port: 8080 }
  periodSeconds: 15
  failureThreshold: 3

readinessProbe:
  httpGet: { path: /actuator/health/readiness, port: 8080 }
  periodSeconds: 10
  failureThreshold: 3
```

Point liveness and readiness at **different** endpoints: liveness checks process alive only; readiness checks downstream deps. Checking deps in liveness causes cascading Pod restarts on dependency blips that restarting cannot fix.
