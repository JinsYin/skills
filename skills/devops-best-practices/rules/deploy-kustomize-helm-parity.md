---
title: Kustomize and Helm render the same resources for every environment
impact: CRITICAL
impactDescription: change landing in one track deploys fine there; other track ships without it, failing only in env deployed by that tool
tags: deploy, kustomize, helm, parity
---

## Kustomize and Helm render the same resources for every environment

`deploy/k8s/` (Kustomize) and `deploy/helm/chart/` (Helm) = two renderings of one deployment. Env var, config key, or Secret key added to one track deploys fine there; other track ships without it, failing or falling back to defaults only in envs deployed by that tool.

Map tracks one-to-one:

| Kustomize | Helm |
|---|---|
| `k8s/base/<resource>.yaml` | `helm/chart/templates/<resource>.yaml` |
| `k8s/overlays/<env>/` | `helm/chart/values-<env>.yaml` |
| env set under `overlays/` | env set of `values-*.yaml` |

**Wrong** — key added to one track only:

```yaml
# deploy/k8s/base/configmap.yaml
data:
  TZ: Asia/Shanghai        # helm/chart/templates/configmap.yaml never got it
```

**Right** — edit both in same task, then verify:

```bash
python3 deploy/scripts/k8s-parity.py              # all envs; exit 0 = in parity
python3 deploy/scripts/k8s-parity.py --env uat    # one env
```

Copy `scripts/k8s-parity.py` from this skill into project `deploy/scripts/` so CI and agents run it. Renders both tracks per env, compares Kind/name sets, ConfigMap + Secret keys (never values), container env names + ports, Ingress `ingressClassName`, `rules` (host/path/pathType/backend), `tls`.

Make both tracks agree on every change: e.g., ops owning prod Secret → `secrets.create: false` in `values-prod.yaml` **and** `$patch: delete` in `overlays/prod/` (else `kubectl apply -k` overwrites real Secret with placeholders).

`--ignore [ENV:]Kind/name` = last resort for tool-specific diff; record each with reason under `deploy/README.md` "Parity exceptions".
