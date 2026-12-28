---
name: devops-best-practices
description: "Local dev env and delivery chain rules and playbooks: Dockerfile, nginx.conf, docker-compose.yml, process-compose.yml, Drone .drone.yml (Kaniko, direct K8s deploy), Kubernetes manifests (Nginx Ingress, Kustomize + Helm parity), and deploy/README.md facts. Use when editing or reviewing these files; hardening frontend Nginx or Ingress against slow-HTTP or missing security headers; triaging pre-launch SAST/DAST/SCA security scan reports (Corax, Mingjian/明鉴, ZAP, 漏扫/代码扫描/安全整改); adding database, cache, MQ, or runnable process; backfilling missing dev env; planning or running delivery phase (containerize, CI, K8s deploy, release); adding module, port, env var, config key, or secret to project with delivery files; or debugging env-only failures (stale deployed image, UID/TZ/ENTRYPOINT drift) — even if no file named."
license: MIT
metadata:
  author: JinsYin
  version: "1.0.0"
---

# DevOps Best Practices

Containerization, local dev env, CI, and Kubernetes delivery rules: 35 rules across 6 categories ordered by **consequence of violation**, plus 4 playbooks.

## How to use this skill

Load only rules matching task — open files on demand via routing table or index below (each rule covers why, wrong example, right example):

```
rules/image-nonroot-explicit-uid.md
rules/deploy-three-probes.md
```

Route by **what you are changing**:

| Task | Read first |
|---|---|
| Editing `Dockerfile` | `image-*` |
| Editing frontend `nginx.conf` | `image-nonroot-explicit-uid`, `image-nginx-http-hardening` |
| Editing `docker-compose.yml` | `compose-*` |
| Editing `process-compose.yml` | `proc-*` |
| Editing CI pipeline (`.drone.yml` / Kaniko) | `ci-*`, `secret-ci-from-store-only` |
| Editing K8s manifests / Ingress / Kustomize overlay / Helm chart | `deploy-*`, `secret-*`, `deploy/README.md` |
| Adding new deployable service end to end | `image-*`, `deploy-*`, `ci-tag-strategy-single-source` |
| Editing any file with credentials | `secret-*` (all 3) |
| Debugging "build green, prod runs old version" | `ci-tag-strategy-single-source`, `deploy-no-latest-in-prod` |
| Debugging "works locally, fails in prod" | `image-tz-explicit`, `image-entrypoint-exec-form-env`, `image-nonroot-explicit-uid` |

Done when every opened rule and applicable playbook check holds in diff and project overrides recorded in `deploy/README.md`.

## Playbooks

Read before acting, not only before editing file:

| Situation | Read |
|---|---|
| First task adding dependency or runnable process; project runs code but lacks `docker-compose.yml` or `process-compose.yml` | `references/dev-env.md` |
| Delivery phase/spec (containerize, CI, deploy, release); new deployable module; any change to project already having delivery files | `references/delivery.md` |
| Drone CI direct deploy to K8s without GitOps / Argo CD | `references/direct-deploy.md` |
| Pre-launch SAST/DAST/SCA or website security scan report (Corax, Mingjian/明鉴, ZAP); release-gate triage or ops handoff | `references/security-scan.md` |

Read project facts (registries, secret names, environments) from `deploy/README.md`; ask if missing, never invent.

## Silent failures

Ops config passes locally, fails in another environment with symptoms far from root cause. Verify before finish:

1. Container runs non-root with numeric `USER 1000:1000` matching K8s `runAsNonRoot: true`, `runAsUser`, `runAsGroup` (`image-nonroot-explicit-uid`, `deploy-securitycontext-match-image`).
2. `ENV TZ` explicit on base image with built-in `tzdata` (zero OS downloads in air-gapped CI), matches `-Duser.timezone` if set (`image-tz-explicit`).
3. Image keeps exec-form `ENTRYPOINT` for PID 1; wrap with `["/bin/sh", "-c"]` + `exec` in K8s `command`/`args` when expanding `$JAVA_OPTS` (`image-entrypoint-exec-form-env`).
4. Kustomize and Helm render identical resources, ConfigMap/Secret keys, ports, Nginx Ingress routes per env via `scripts/k8s-parity.py` (`deploy-kustomize-helm-parity`, `deploy-ingress-nginx`).
5. Prod uses deterministic tags (never `latest`) aligned with CI single-source tag strategy (`ci-tag-strategy-single-source`, `deploy-no-latest-in-prod`).
6. Every `docker-compose.yml` env var uses `${VAR:-default}` (never `:?`); `process-compose -u .process-compose.sock up -D` sole start command, `*.sock` gitignored (`compose-parameterize-env`, `proc-deps-via-compose-wait`, `proc-uds-socket-path`).
7. Templates hold `CHANGE_ME` placeholders only; real secrets stay gitignored or in CI `from_secret` (`secret-*`).
8. Frontend `nginx.conf` sets slow-HTTP timeouts (`keepalive_time`, `client_header_timeout`, `client_body_timeout`), `server_tokens off`, and repeats security `add_header` directives inside every `location` defining `Cache-Control` (`image-nginx-http-hardening`).

## Categories and impact

Graded by **consequence of violation** and distance from root cause: CRITICAL = prod outage, security hole, or direct build/deploy failure; HIGH = runs locally, breaks on env switch, scaling, or debugging; MEDIUM = inconsistency or efficiency loss; LOW = style.

| Priority | Category | Impact | Prefix | Rules |
|---|---|---|---|---|
| 1 | Image build | CRITICAL | `image-` | 8 |
| 2 | Deployment manifests | CRITICAL | `deploy-` | 7 |
| 3 | Secrets & config | CRITICAL | `secret-` | 3 |
| 4 | Local dependencies | HIGH | `compose-` | 4 |
| 5 | CI pipeline | HIGH | `ci-` | 8 |
| 6 | Local processes | MEDIUM | `proc-` | 5 |

## Rule index

### 1. Image build (CRITICAL)

- `image-base-registry-arg` — Parameterize trailing-slash base image prefix via global ARG (no hardcoded `/library/`) so local and CI both pull
- `image-copy-artifact-exact-name` — COPY artifacts by exact filename; unmatched globs fail on last layer after full build
- `image-entrypoint-exec-form-env` — Exec-form `ENTRYPOINT` skips shell expansion; wrap in K8s `command`/`args` when injecting `$JAVA_OPTS`
- `image-layer-cache-manifest-first` — COPY dependency manifests and install in strict lockfile mode before source; pin mirror-present versions instead of local public-registry fallbacks
- `image-multistage-split` — Split builder and runner stages; keep compilers, source, private credentials out of prod images
- `image-nginx-http-hardening` — Frontend `nginx.conf` slow-HTTP timeouts (`keepalive_time`), `server_tokens off`, SPA-safe security headers, and `add_header` repetition inside child `location`s
- `image-nonroot-explicit-uid` — Non-root numeric `USER 1000:1000`; reuse `node` or remove pre-existing UID 1000; disable port redirects in non-root Nginx
- `image-tz-explicit` — Explicit `ENV TZ` on built-in `tzdata` base image; zero OS downloads in air-gapped CI

### 2. Deployment manifests (CRITICAL)

- `deploy-base-overlay-diff-only` — Shared manifests in `base`, per-env deltas only in overlays so `base` fixes propagate
- `deploy-config-secret-split` — Non-sensitive config in ConfigMap, rotatable secrets in Secret, injected via `envFrom`
- `deploy-ingress-nginx` — `networking.k8s.io/v1`, `spec.ingressClassName: nginx`, HuaweiCloud CCE doc comment, HTTP-only default (no `spec.tls`), `<path>` + numeric service port, Kustomize/Helm parity
- `deploy-kustomize-helm-parity` — Kustomize and Helm render identical resources and keys per env; verify via `scripts/k8s-parity.py`
- `deploy-no-latest-in-prod` — Pin deterministic tags with `imagePullPolicy: IfNotPresent` in prod; `latest` breaks traceability and rollbacks
- `deploy-securitycontext-match-image` — Match `runAsUser`/`runAsGroup` to image UID/GID; require `runAsNonRoot: true`
- `deploy-three-probes` — Cover slow startup with `startupProbe`; split liveness (process alive) and readiness (downstream deps) endpoints

### 3. Secrets & config (CRITICAL)

- `secret-ci-from-store-only` — Read CI secrets only via `from_secret`; inject into `commands:` steps via `environment`
- `secret-never-commit-real` — Commit example templates only, gitignore real credentials; rotate any committed secret as leaked
- `secret-placeholder-explicit` — Unmistakable, grep-able `CHANGE_ME` placeholders; realistic fakes ship silently to prod

### 4. Local dependencies (HIGH)

- `compose-healthcheck-start-period` — Probe real serviceability, size `start_period` for cold first-time init; gate dependents on `service_healthy`
- `compose-optional-behind-profile` — Optional/backup services behind `profiles`; default `up` launches required deps only
- `compose-parameterize-env` — Parameterize host ports, tags, `DOCKER_REGISTRY_MIRROR` with `${VAR:-default}` (ban `:?`); commit `.env.example`
- `compose-platform-only-when-no-native` — Add `platform` only after verifying no native arch exists; comment why inline

### 5. CI pipeline (HIGH)

- `ci-anchor-repeated-values` — Centralize registry, repo, Dockerfile, tag, step tool images (`KANIKO_IMAGE`/`DEPLOY_IMAGE` full refs), consumed mirror `build_args` (no empty `ALPINE_MIRROR`), `DRONE_OUTPUT` under `global-variables:` anchors
- `ci-build-inside-container` — Pin explicit container images on build/deploy steps; air-gapped CI relays via offline `save`/`load`/`push` with public visibility or Runner pull auth
- `ci-drone-annotated-steps` — Concise Chinese header/step comments and block-style YAML (no inline `{}`/`[]`) in `.drone.yml`
- `ci-drone-dag-parallelism` — Parallel independent builds (omit `depends_on` with fan-in step, else `depends_on` listing `clone`); wire downstream steps via `depends_on`
- `ci-drone-platform-explicit` — Top-level `platform` (`os: linux`, team default `arch: arm64`) so Drone never defaults to wrong arch
- `ci-explicit-event-scope` — Scope top-level `trigger` (`ref` + `event`) and every step `when.event` (plus `when.target` + `when.ref` `refs/tags/*` for tag-bound `promote`)
- `ci-kaniko-image-build` — Build all images with pinned `*KANIKO_IMAGE` (`plugins/kaniko:1.13.7` or internal mirror), `DRONE_OUTPUT`, `context: .`, `skip_tls_verify: true`, consumed mirror `build_args`
- `ci-tag-strategy-single-source` — Derive CI push tags and deployment manifest tags from one rule to prevent stale deployed images

### 6. Local processes (MEDIUM)

- `proc-deps-via-compose-wait` — `process-compose` sole start command; one-shot `deps` runs `docker compose up --wait`
- `proc-guard-before-start` — Front-of-chain guard process for error-prone startup prerequisites; exit non-zero and print fix
- `proc-no-hardcoded-host-paths` — Inherit launching shell env; keep machine-local paths like `JAVA_HOME` out of tracked `process-compose.yml`
- `proc-oneshot-restart-no` — `restart: "no"` on one-shot processes; gate dependents on `process_completed_successfully`
- `proc-uds-socket-path` — Bind `process-compose` to project Unix domain socket (`-u .process-compose.sock`) to avoid port 9876 collisions; ignore `*.sock`

## Relationship to project conventions

Cross-project baseline (team defaults: `plugins/kaniko:1.13.7`, `platform: linux/arm64`, `skip_tls_verify: true`, Nginx Ingress without TLS). Project repo URLs, secret names, module names, registry hosts, and default overrides live in project `deploy/README.md` (or `CLAUDE.md` / `AGENTS.md`). Project conventions win on conflict.

## Full compiled version

`AGENTS.md` serves tools without progressive disclosure. Edit `rules/` and rebuild via `scripts/build.sh` — never edit `AGENTS.md` directly:

```bash
bash scripts/build.sh
```
