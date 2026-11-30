---
title: Split non-sensitive config into ConfigMap and secrets into Secret, injected via envFrom
impact: CRITICAL
impactDescription: Sensitive values placed in ConfigMaps appear in plaintext in kubectl describe and manifest repos
tags: deploy, k8s, config, secret
---

## Split non-sensitive config into ConfigMap and secrets into Secret, injected via envFrom

ConfigMap values appear plaintext in `kubectl describe`, events, and Git repos where broad read (`kubectl get configmap -o yaml`) is common.

Rule: **any value needing rotation on leak goes in `Secret`**.

**Right:**

```yaml
envFrom:
  - configMapRef:
      name: app-config      # endpoints, timeouts, feature flags, log levels
  - secretRef:
      name: app-secret      # passwords, keys, tokens
```

Inject via `envFrom` instead of per-key `env: - name/valueFrom` so new keys edit ConfigMap only; per-key wiring silently leaves missed services with empty values.

Keep real `Secret` manifests out of Git (`secret-never-commit-real`); commit `secret.example.yaml` only.
