---
title: Keep shared resources in base and only per-env diffs in overlays
impact: HIGH
impactDescription: Copying full manifests into overlays stops fixes in base from propagating across environments
tags: deploy, k8s, kustomize, helm
---

## Keep shared resources in base and only per-env diffs in overlays

Kustomize overlays (and Helm values files) exist for **diffs**. Copying whole `Deployment` into overlay detaches env from `base`: probe, `securityContext`, and label fixes in `base` never propagate, while `kubectl apply` succeeds silently.

Put only env deltas in overlays: namespace, replicas, resource limits, image tags, hostnames/IPs, env labels. **Everything else stays in `base`.**

**Right:**

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

resources:
  - ../../base
  - secret.yaml

namespace: app-prod
commonLabels:
  env: prod

images:
  - name: registry.internal/org/app
    newTag: 1.4.2

patches:
  - path: replicas-patch.yaml
```

If overlay patch keeps growing, parameterize that variation in `base` instead of stacking patches.
