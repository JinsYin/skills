# Sections

Category order, impact levels, descriptions parsed by `scripts/build.sh`. Section ID in parentheses = rule filename prefix.

Impact grades **consequence of violation** and distance from root cause (rules silent locally that fail in prod start at HIGH):

| Level | Meaning |
|---|---|
| CRITICAL | Prod outage, security hole, or direct build/deploy failure |
| HIGH | Runs locally, breaks on env switch, scaling, or debugging |
| MEDIUM | Inconsistency or efficiency loss; behavior stays correct |
| LOW | Style preference |

---

## 1. Image Build (image)

**Impact:** CRITICAL
**Description:** Multi-stage splits, explicit numeric non-root UIDs, global registry ARG, built-in `tzdata`, manifest-first layer caching. Build errors surface immediately; runtime defects (UID mismatch, UTC drift, unexpanded env vars) surface only after deploy, far from root cause.

## 2. Deployment Manifests (deploy)

**Impact:** CRITICAL
**Description:** K8s, Kustomize, Helm base-overlay diffs, Nginx Ingress (`networking.k8s.io/v1` + `ingressClassName: nginx`, HTTP-only default), three probes, securityContext alignment, ConfigMap/Secret split. Manifest errors break startup or routing; misconfigured probes route traffic to unready Pods silently.

## 3. Secrets & Config (secret)

**Impact:** CRITICAL
**Description:** Commit templates only, `CHANGE_ME` placeholders, CI secrets exclusively via `from_secret`. Committed secrets live forever in Git history and need immediate rotation.

## 4. Local Dependencies (compose)

**Impact:** HIGH
**Description:** `docker-compose.yml` profiles, readiness healthchecks, env parameterization with defaults, minimal `platform` overrides for single-command local startup.

## 5. CI Pipeline (ci)

**Impact:** HIGH
**Description:** Drone `.drone.yml` pinned `plugins/kaniko`, explicit `platform`, dual-layer `trigger`/`when` scoping, `global-variables:` anchors, DAG parallelism, Chinese step annotations, single-source tag strategy. CI feedback takes minutes after push; enforce constraints while authoring YAML.

## 6. Local Processes (proc)

**Impact:** MEDIUM
**Description:** `process-compose.yml` single entrypoint, Unix socket isolation, one-shot `restart: "no"`, startup prerequisite guards, portable shell-inherited paths.
