# DevOps Best Practices

> Generated from `rules/` by `scripts/build.sh`. Do not edit by hand.
> Generated at: 2026-12-28 11:25:33

## 1. Image Build


### Parameterize base image prefix with a global ARG

Local dev machines and CI runners use **different registries**: local hits public mirror, CI hits internal registry with no internet. Hardcoding registry in `FROM` breaks pulls on one side.

`ARG` before first `FROM` = **global ARG** visible to every `FROM`; `ARG` after `FROM` scopes only to that stage.

**Include trailing slash in prefix, never hardcode `/library/` in `FROM`**: public mirrors use `m.daocloud.io/docker.io/library/`, internal SWR / Harbor use `registry.internal/lib/` (different path depth). Direct `${BASE_REGISTRY}image:tag` switches cleanly; never copy `docker-compose.yml` bare-hostname style (see `compose-parameterize-env`).

**Wrong (air-gapped CI runner cannot reach Docker Hub; build fails):**

```dockerfile
FROM maven:3.9.9-eclipse-temurin-21 AS builder
FROM eclipse-temurin:21-jre AS runner
```

**Right (local default, CI overrides via `--build-arg`):**

```dockerfile
# Global ARG: must be declared before the first FROM
ARG BASE_REGISTRY=m.daocloud.io/docker.io/library/

FROM ${BASE_REGISTRY}maven:3.9.9-eclipse-temurin-21 AS builder
FROM ${BASE_REGISTRY}eclipse-temurin:21-jre AS runner
```

```bash
docker build --build-arg BASE_REGISTRY=registry.internal/lib/ .
```

**Exception:** Images publishing native multi-arch manifests only on one registry (mirrors serve wrong arch) → pull direct and comment why inline.


### COPY build artifacts by exact filename instead of globs

`COPY --from=builder /build/target/app-*.jar app.jar` assumes version suffix in artifact name. Build config changes (Maven `<finalName>`, Vite `build.outDir`) drop or rename suffix, breaking glob on **final layer** after minutes of compilation with generic "file not found".

**Wrong (assumes version suffix):**

```dockerfile
COPY --from=builder /build/target/app-*.jar app.jar
```

**Right (fixed artifact name in build config + module via ARG):**

```dockerfile
ARG MODULE=app
# pom sets <finalName>${project.artifactId}</finalName> -> output is ${MODULE}.jar
COPY --chown=1000:1000 --from=builder /build/${MODULE}/target/${MODULE}.jar app.jar
```

If build tool cannot fix filename, rename artifact to deterministic name at end of builder stage, then `COPY` exact path into runner.


### Exec-form ENTRYPOINT does not expand environment variables

`ENTRYPOINT ["java", "-jar", "app.jar"]` uses exec form without shell, so `$JAVA_OPTS` passes literally or drops. Container boots and logs normally while injected JVM flags (timezone, heap, GC) silently do nothing.

Keep exec form in image (PID 1 receives `SIGTERM`); wrap with explicit shell in K8s `command`/`args` when variable expansion needed.

**Wrong (JAVA_OPTS from ConfigMap never expands):**

```dockerfile
ENTRYPOINT ["java", "$JAVA_OPTS", "-jar", "/app/app.jar"]
```

**Right (exec form in image; override `command`/`args` in K8s for expansion):**

```dockerfile
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
```

```yaml
# K8s side: wrap with sh -c and use exec so java remains PID 1
command: ["/bin/sh", "-c"]
args: ["exec java $JAVA_OPTS -jar /app/app.jar"]
```


### Copy dependency manifests and install before copying source code

Docker caches per layer: changing any layer input invalidates **that layer and every layer after**. Source changes far more often than manifests; `COPY` source after dependency install. Reversed order never errors — just reinstalls all deps on every code edit, adding minutes per CI push.

**Wrong (any source edit forces full reinstall):**

```dockerfile
COPY . .
RUN pnpm install --frozen-lockfile
RUN pnpm build
```

**Right (dependency layer invalidates only on manifest change):**

```dockerfile
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . ./
RUN pnpm build
```

Install in strict lockfile mode (`--frozen-lockfile` / `npm ci` / `mvn -o`), or cache hits can still resolve different versions from local dev. Pin a mirror-present version in the lockfile when a mirror returns 404 — never add a local-only fallback to a public registry (`registry.npmjs.org`), which lets local builds pass while air-gapped CI fails 404 on the same lockfile.


### Split build and runtime stages so runner carries only the runtime

Multi-stage builds shrink both image size and **attack surface**. Single-stage images leave JDK/Node toolchains, source, and build-time private registry credentials in prod layers; deleting in later layer leaves earlier layers extractable.

Pick minimal runtime for final stage: JRE over JDK for Java, Nginx over Node for static frontends.

**Wrong (toolchain and `.m2/settings.xml` private credentials stay in layers forever):**

```dockerfile
FROM maven:3.9.9-eclipse-temurin-21
COPY . .
RUN mvn package
ENTRYPOINT ["java", "-jar", "target/app.jar"]
```

**Right (only built artifact enters runner):**

```dockerfile
FROM ${BASE_REGISTRY}maven:3.9.9-eclipse-temurin-21 AS builder
WORKDIR /build
COPY . .
RUN mvn -pl ${MODULE} package -am

FROM ${BASE_REGISTRY}eclipse-temurin:21-jre AS runner
WORKDIR /app
COPY --from=builder /build/${MODULE}/target/${MODULE}.jar app.jar
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
```


### Harden frontend Nginx against slow HTTP attacks and missing security headers

Container Nginx serving SPA static bundles ships with permissive 60s read timeouts and zero security response headers, failing pre-launch DAST scans on Slow HTTP DoS and missing headers.

**Slow-HTTP & fingerprint baseline (`http` block):**

- Set `server_tokens off;` to suppress version banners.
- Bound slow requests and total connection lifetime: `client_header_timeout 10s;`, `client_body_timeout 10s;`, `send_timeout 15s;`, `keepalive_timeout 30s;`, `keepalive_time 60s;` (Nginx 1.19.10+ caps trickle-byte keep-alive renewal), `reset_timedout_connection on;`, `client_max_body_size 1m;`.

**SPA-safe security headers (`always` on every response):**

- `X-Frame-Options "SAMEORIGIN"`: avoid `DENY` when app previews PDFs in same-origin `blob:` `<iframe>`.
- `Content-Security-Policy`: match actual app needs — e.g. allow `style-src 'self' 'unsafe-inline'` if components set inline `style`, `img-src 'self' data: blob:` for converted DOCX/image previews, `frame-src 'self' blob:` for PDF previews, `frame-ancestors 'self'`, `base-uri 'self'`, `form-action 'self'`.
- `Strict-Transport-Security "max-age=31536000"`: omit `includeSubDomains` unless every sibling subdomain serves HTTPS permanently.
- `X-Content-Type-Options "nosniff"`, `Referrer-Policy "strict-origin-when-cross-origin"`, `Cross-Origin-Opener-Policy "same-origin"`, `Cross-Origin-Resource-Policy "same-origin"`, standard plural `Permissions-Policy "camera=(), microphone=(), geolocation=()"`.
- Add legacy scan-compat headers (`X-Permitted-Cross-Domain-Policies "none"`, `X-Download-Options "noopen"`, `X-XSS-Protection "1; mode=block"`) only when compliance scanners require zero-finding sweeps.
- Keep `Clear-Site-Data` strictly on backend logout endpoints — never on `/` or static Nginx (wipes sessions on every page load).

**Silent pitfall — `add_header` inheritance:** declaring any `add_header` (such as `Cache-Control`) inside a `location` block silently discards **all** `server`-level `add_header` directives.

**Wrong (`location` `Cache-Control` drops every `server` security header):**

```nginx
server {
  add_header X-Frame-Options "SAMEORIGIN" always;
  add_header X-Content-Type-Options "nosniff" always;

  location = /index.html {
    add_header Cache-Control "no-cache" always; # drops X-Frame-Options and X-Content-Type-Options!
  }
}
```

**Right (keep `nginx.conf` self-contained or include shared snippet in every `location` with `add_header`):**

```nginx
http {
  server_tokens off;
  client_header_timeout 10s;
  client_body_timeout 10s;
  send_timeout 15s;
  keepalive_timeout 30s;
  keepalive_time 60s;
  reset_timedout_connection on;
  client_max_body_size 1m;

  server {
    listen 8080;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    # ...remaining security headers...

    location = /index.html {
      add_header Cache-Control "no-cache" always;
      add_header X-Frame-Options "SAMEORIGIN" always;
      add_header X-Content-Type-Options "nosniff" always;
      # repeat full security header block here and in location /assets/
    }
  }
}
```

Verify with real `nginx` container smoke test across `/`, `/index.html`, and `/assets/*` that every route returns both `Cache-Control` and all security headers.


### Run non-root with an explicit numeric UID and GID

Root containers grant host privilege on escape. Creating user alone is not enough — **pin numeric UID/GID explicitly to match deployment manifest**.

`useradd -r` assigns arbitrary system UID (100–999); K8s `runAsUser: 1000` / `fsGroup: 1000` expects 1000. Mismatch lets `fsGroup` chown mounted volumes away from process — failing with "permission denied" while root cause hides in Dockerfile.

**Base-image pitfalls:**
- Ubuntu 24.04 (`noble`, incl. `eclipse-temurin:21-jre`) pre-creates `ubuntu` at UID/GID `1000`; `groupadd -g 1000` exits 4 unless removed first.
- Official `node:*` ships `node(1000:1000)`; reuse and assert `[ "$(id -u node)" = "1000" ] && [ "$(id -g node)" = "1000" ]` at build time.
- Alpine uses `addgroup -g 1000 -S app && adduser -u 1000 -G app -S -H -s /sbin/nologin app` (no `groupadd`/`useradd`).

**Wrong (unpredictable system UID):**

```dockerfile
RUN useradd -r -s /usr/sbin/nologin app
USER app
```

**Right (free UID 1000 if occupied, pin 1000:1000, switch by numeric UID:GID):**

```dockerfile
# userdel is a harmless no-op on non-Ubuntu base images
RUN userdel -r ubuntu 2>/dev/null || true \
 && groupadd -g 1000 app \
 && useradd -u 1000 -g 1000 -m -s /usr/sbin/nologin app

COPY --chown=1000:1000 --from=builder /build/target/app.jar app.jar
# Use numeric UID:GID, not username: K8s runAsNonRoot: true without runAsUser requires numeric UID or fails with CreateContainerConfigError
USER 1000:1000
```

**Non-root Nginx:** listen on unprivileged port (e.g., `8080`), put `pid` and temp dirs under `/tmp`, set `port_in_redirect off; absolute_redirect off;` so 301 redirects behind Ingress never leak `:8080`.

Align deployment manifest (`deploy-securitycontext-match-image`).


### Set timezone explicitly using built-in tzdata images with zero OS package downloads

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

## 2. Deployment Manifests


### Keep shared resources in base and only per-env diffs in overlays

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


### Split non-sensitive config into ConfigMap and secrets into Secret, injected via envFrom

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


### Standardize Kubernetes Ingress on networking.k8s.io/v1 with Nginx ingressClassName

Omitting `spec.ingressClassName` or using deprecated `kubernetes.io/ingress.class` annotation fails on newer clusters or lets HuaweiCloud CCE provision default ELB Ingress instead of Nginx, leaving routes unreachable after `kubectl apply` succeeds.

**Required fields and defaults:**

- **Header comment** — put `# HuaweiCloud CCE: https://support.huaweicloud.com/usermanual-cce/cce_10_0364.html` at top of every generated `ingress.yaml`.
- **API and class** — `apiVersion: networking.k8s.io/v1`, `kind: Ingress`, `spec.ingressClassName: nginx` (team default; override only per `deploy/README.md`).
- **HTTP-only default** — omit `spec.tls` (TLS terminates upstream or stays internal); add `spec.tls` only when `deploy/README.md` requires in-cluster TLS.
- **Rules and backend** — explicit `host`, `<path>`, `pathType: Prefix` (or `Exact` when needed), numeric `backend.service.port.number` matching target Service `port`.
- **Kustomize and Helm dual-track** — omit env `metadata.namespace` in `k8s/base/ingress.yaml` (`overlays/<env>/kustomization.yaml` injects `namespace:`), patch per-env `host` in overlays (`deploy-base-overlay-diff-only`); render `metadata.namespace` and `spec.rules` from `values-<env>.yaml` in Helm (`deploy-kustomize-helm-parity`).

**Hardening & gateway boundary:**

- **Anti-Slowloris standard annotations** — set `nginx.ingress.kubernetes.io/limit-connections` (e.g. `"50"`), `proxy-connect-timeout` (`"10"`), and `proxy-send-timeout` (`"30"`) identically in Kustomize and Helm; keep `proxy-body-size` and `proxy-read-timeout` sized for legitimate uploads and streaming downloads.
- **Controller ConfigMap vs. snippets** — `client-header-timeout`, `client-body-timeout`, and `keep-alive` live in the Nginx Ingress Controller global `ConfigMap`; avoid `configuration-snippet` (frequently disabled on CCE/hardened clusters).
- **Upstream LB boundary** — when an upstream cloud LB (e.g. public ELB) terminates HTTPS/TCP before Ingress, edge slow-HTTP timeouts, TLS cipher suites, and LB `Server` headers must be changed on the LB itself alongside cluster hardening.

**Wrong** — legacy annotation, unrequested `spec.tls`, hardcoded env namespace in Kustomize base:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: app-ingress
  namespace: app-prod                       # hardcoded in k8s/base; breaks overlay reuse
  annotations:
    kubernetes.io/ingress.class: "nginx"    # deprecated; use spec.ingressClassName
spec:
  tls:                                      # unrequested TLS; breaks HTTP if Secret missing
    - hosts: [app.example.com]
      secretName: app-tls
  rules:
    - host: app.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: app-frontend
                port:
                  number: 80
```

**Right** — rendered Ingress shape (Kustomize overlay and Helm template outputs match):

```yaml
# HuaweiCloud CCE: https://support.huaweicloud.com/usermanual-cce/cce_10_0364.html
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: <name>
  namespace: <namespace>
spec:
  ingressClassName: nginx # nginx ingress
  rules:
    - host: <host>
      http:
        paths:
          - path: <path>
            pathType: Prefix
            backend:
              service:
                name: <service_name>
                port:
                  number: <service_port>
```

Kustomize base, overlay patch, Helm template skeletons: `references/delivery.md`.


### Kustomize and Helm render the same resources for every environment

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


### Pin deterministic image tags in production; never use latest

`latest` depends on whatever sits in registry at pull time. Applying same manifest twice pulls different images with zero Git diff — postmortems cannot identify running commit, and `kubectl rollout undo` reverts manifest while pulling same `latest` image.

| Environment | Tag | Reason |
|---|---|---|
| Local / dev | `latest` OK | Tracks head; cheap rebuild |
| Test / staging | `latest` OK | CI targets newest build |
| **Production** | **Deterministic version required** | Traceable, rollback-safe |

Pair deterministic prod tags with `imagePullPolicy: IfNotPresent` (immutable tags skip redundant pulls). Set `imagePullPolicy: Always` on `latest` envs so stale node caches never serve old builds.

Derive manifest tags from CI tag strategy (`ci-tag-strategy-single-source`), never separate manual convention.


### Match securityContext UID/GID to the user created in the image

`runAsUser` runs process with raw numeric ID without verifying existence in image. Image UID 1001 vs manifest 1000 runs as **non-existent user**: `whoami` fails, `$HOME` missing, username-based permission checks break.

On mounted volumes, `fsGroup` chowns volume to configured GID; mismatched process GID loses write access to its own data dir.

**Right (matching UID across Dockerfile and manifest, annotated inline):**

```yaml
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000     # matches useradd -u 1000 in Dockerfile
    runAsGroup: 1000
    # Omit fsGroup when no PVC is mounted — recursive chown is expensive on large volumes
```

`runAsNonRoot: true` is mandatory safety net: if image omits `USER`, Pod refuses start instead of silently running root.


### Separate the three probes; cover slow startup with startupProbe instead of raising initialDelaySeconds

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

## 3. Secrets & Config


### Read CI credentials only from the secret store, never inline in YAML

CI configs (`.drone.yml`, `.gitlab-ci.yml`, workflows) live in Git and build logs are team-visible; inline credentials leak twice.

Declare secret references only, never literal values:

```yaml
# Drone
username:
  from_secret: docker_username

# GitHub Actions
password: ${{ secrets.REGISTRY_PASSWORD }}

# GitLab CI — define in project CI/CD Variables; reference variable name only in YAML
```

**Plugin vs. raw command steps:** Plugins resolve `settings.<key>.from_secret`, whereas custom `commands:` steps bypass plugin resolution. Inject via `environment` first, then reference env var in shell:

```yaml
- name: deploy-sdk
  image: maven:3.9.9-eclipse-temurin-21
  environment:
    NEXUS_PASSWORD:
      from_secret: nexus_password
  commands:
    - mvn deploy -Dnexus.password=$NEXUS_PASSWORD
```

Referencing env var keeps secret out of `set -x` echo.


### Commit example templates only and gitignore real credentials

Never commit real credentials. Deleting in later commit leaves them forever in `git log -p`, clones, and forks — treat any committed secret as leaked and rotate immediately.

Block entry in `.gitignore`:

```gitignore
# Real credential files — never commit
deploy/k8s/overlays/*/secret.yaml
deploy/release/systemd/*.env
.env

# Templates MUST be committed so operators know every required key
!deploy/k8s/base/secret.example.yaml
!.env.example
```

Keep templates and real files paired: templates live in Git with every required key and placeholder; real files stay gitignored and filled locally by operator.

**Update both files when adding sensitive key.** Editing real file alone omits key for next deployer, causing silent runtime failure instead of startup error.


### Make placeholder values unmistakably fake so they cannot ship to production

Placeholders like `password123`, `test-key`, or `changeme` look real — deployers skip them and ship to prod without failing startup, silently neutering encryption, signing, or auth.

Placeholders must be unmistakably fake at glance and grep-able.

**Wrong:**

```yaml
APP_CRYPTO_SM4_KEY: "0123456789abcdef"    # looks like a valid hex key
DB_PASSWORD: "password"
```

**Right:**

```yaml
APP_CRYPTO_SM4_KEY: "CHANGE_ME"
DB_PASSWORD: "CHANGE_ME"
```

Enforce in go-live checklist:

```bash
grep -rn 'CHANGE_ME' deploy/ && echo "Unreplaced CHANGE_ME placeholder found" && exit 1
```

**Local dev exception:** Fixed weak passwords strictly for local dev may be pre-filled with inline "local dev only" comment if file never reused elsewhere.

## 4. Local Dependencies


### Add healthchecks to dependency services and size start_period for cold init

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


### Put optional and backup services behind profiles so they stay off by default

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


### Parameterize tags, host ports, and registry mirror with defaults and .env.example; ban `:?`

Dev machines vary in occupied host ports, registry mirrors, and test DB versions. Handling these by editing tracked `docker-compose.yml` creates dirty worktrees and accidental commits.

```yaml
services:
  opengauss:
    image: ${OPENGAUSS_REGISTRY:-docker.io}/enmotech/opengauss-lite:${OPENGAUSS_IMAGE_TAG:-5.0.3}
    ports:
      # Override OPENGAUSS_HOST_PORT=5433 in .env if host 5432 is busy
      - "${OPENGAUSS_HOST_PORT:-5432}:5432"
```

Local openGauss: use multi-arch `enmotech/opengauss-lite` (avoids MOT NUMA crash on non-NUMA VMs like Apple Silicon/OrbStack, needs no `privileged`); default registry to `docker.io` because `docker.m.daocloud.io` allowlist rejects `opengauss/*` and `enmotech/opengauss-lite`.

Four rules:

- **Always provide defaults (`${VAR:-default}`); ban `${VAR:?error}` / `${VAR?error}`:** Fresh clones boot zero-config (`${DOCKER_REGISTRY_MIRROR:-docker.m.daocloud.io}` for mirrored images; per-service `${<SVC>_REGISTRY:-docker.io}` when mirror allowlist rejects namespace, e.g. `enmotech/opengauss-lite`). `?` aborts startup when `.env` missing.
- **Keep distinct from Dockerfile `BASE_REGISTRY`:** Compose mixes `library/` and third-party namespaces → bare hostname (`DOCKER_REGISTRY_MIRROR`); Dockerfile needs trailing-slash prefix (`BASE_REGISTRY`, `image-base-registry-arg`). Distinct names avoid `.env` collisions.
- **Gitignore `.env`, commit `.env.example`:** List every overridable var with comments in `.env.example`.
- **Parameterize host ports only, never container ports:** Container port changes cascade through healthchecks and service URLs.

**Wrong (`?` fails startup when `.env` missing):**

```yaml
services:
  postgres:
    image: ${DOCKER_REGISTRY_MIRROR:?err}/library/postgres:${POSTGRES_TAG:?err}
    ports:
      - "${POSTGRES_HOST_PORT:?PORT must be set}:5432"
```

**Right (safe out-of-the-box defaults):**

```yaml
services:
  postgres:
    image: ${DOCKER_REGISTRY_MIRROR:-docker.m.daocloud.io}/library/postgres:${POSTGRES_TAG:-16}
    ports:
      - "${POSTGRES_HOST_PORT:-5432}:5432"
```

Parameterize **env differences only**, never service names or network topology.


### Declare platform only when an image lacks a native architecture variant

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

## 5. CI Pipeline


### Centralize repeated values in top-level global-variables YAML anchors

Repeating registry host, tag strategy, Dockerfile path, or mirror `build_args` across steps causes silent partial edits — missed steps succeed while pushing to stale registries or unreachable mirrors.

Declare all YAML anchors under one top-level `global-variables:` mapping right after `platform:`, with brief purpose comments. Use `global-variables:` over top-level `x-*` keys or anchors inside `steps:`.

**Centralize values changing together:**

- Registry & image repos: `DOCKER_REGISTRY`, `REPO_<SERVICE>`
- Shared Dockerfile paths: `DOCKERFILE_<ROLE>`
- Tag strategy: `DOCKER_TAG` (`${DRONE_TAG:-latest}`)
- Mirror `build_args`: `BASE_REGISTRY_ARG` + consumed language mirrors (`NPM_REGISTRY_ARG`, Maven); add OS mirror (`ALPINE_MIRROR_ARG`) only if Dockerfile installs OS packages from verified internal mirror — omit empty `${ALPINE_MIRROR:-}` (air-gapped CI hits public `dl-cdn.alpinelinux.org` and times out)
- Kaniko output path: `DRONE_OUTPUT` (`/tmp/drone-output`)
- Step tool images: `KANIKO_IMAGE`, `DEPLOY_IMAGE` — full image refs; YAML anchors cannot concat strings and Drone `envsubst` expands built-in `DRONE_*` metadata only (ignores custom vars, `global-variables:`, secrets, `DRONE_RUNNER_ENVIRON`)
- Overridable external service endpoints/paths via `${VAR:-default}` when needed

Keep single-use per-service args (`MODULE=app-api`) inline in step.

```yaml
# 全局变量定义（YAML anchor，供各步骤复用，避免硬编码重复）
global-variables:
  DOCKER_REGISTRY:     &DOCKER_REGISTRY     registry.example.com
  REPO_API:            &REPO_API            registry.example.com/org/app-api
  DOCKERFILE_BACKEND:  &DOCKERFILE_BACKEND  deploy/docker/Dockerfile.backend
  # tag 策略：push 落 latest（预发），打 tag 落版本号（生产）
  DOCKER_TAG:          &DOCKER_TAG          ${DRONE_TAG:-latest}
  # 基础镜像与语言包源：CI 走内网源（构建期默认零 OS 下包）
  BASE_REGISTRY_ARG:   &BASE_REGISTRY_ARG   'BASE_REGISTRY=registry.example.com/lib/'
  NPM_REGISTRY_ARG:    &NPM_REGISTRY_ARG    'NPM_REGISTRY=https://npm.example.com'
  # kaniko 插件输出文件路径（修复 "open : no such file or directory" 错误）
  DRONE_OUTPUT:        &DRONE_OUTPUT        /tmp/drone-output
  # 工具镜像：留空前缀即走官方源；走私有仓库前缀时须确保镜像公开或配置 Runner 拉取凭据
  KANIKO_IMAGE:        &KANIKO_IMAGE        registry.example.com/lib/plugins/kaniko:1.13.7

steps:
  - name: build-api
    image: *KANIKO_IMAGE
    environment:
      DRONE_OUTPUT: *DRONE_OUTPUT
    settings:
      registry: *DOCKER_REGISTRY
      repo: *REPO_API
      dockerfile: *DOCKERFILE_BACKEND
      tags:
        - *DOCKER_TAG
      build_args:
        - *BASE_REGISTRY_ARG
        - MODULE=app-api
```


### Run build and deploy steps inside pinned container images, never on host tools

Calling runner-host `mvn` or `node` ties outputs to host state; adding, upgrading, or swapping runners silently alters artifacts without error.

Pin explicit container image on every build/deploy step to **at least minor version (prefer patch)**:

```yaml
- name: deploy-sdk
  image: maven:3.9.9-eclipse-temurin-21     # never maven:latest
  commands:
    - mvn deploy
```

Align tool versions across pipeline steps (never build on `temurin-21`, run on `temurin-17`) and with local dev (Node 24 in CI vs Node 20 locally changes native prebuilds even under `pnpm install --frozen-lockfile`).

**Air-gapped / internal CI step tool images:** Transfer tool images (`plugins/kaniko`, `alpine/k8s`) for target arch via offline relay (`docker pull --platform <arch>` -> `docker save` -> transfer -> `docker load` -> `docker tag` -> `docker push`), preserving upstream `<namespace>/<repo>` path (`registry.example.com/lib/plugins/kaniko:1.13.7`, `registry.example.com/lib/alpine/k8s:1.28.15`).

**Step image visibility & Runner pull auth:** Drone plugin `settings.username`/`password` auth only in-container app pushes/pulls, not Runner host pulling step `image:`. New private-registry repos default private — set public in console (or configure `image_pull_secrets` / Runner host login), else step fails with `denied: You may not login yet`.


### Annotate pipeline header and every step in .drone.yml

`.drone.yml` hides conditional triggers (`push`/`tag`/`promote`), shared-Dockerfile `build_args`, and out-of-band Drone secrets. Add concise Chinese comments in two places:

1. **File header**: title (`<Project> CI Pipeline（Drone CI + kaniko）`), purpose, per-step overview, trigger summary.
2. **Before each step**: 1–4 lines covering role, parallelism/`depends_on`, trigger scope (`promote`/tag-only), required Drone secret names, caveats (`MODULE=` arg, Maven `-s`, etc.).
3. **Block-style YAML**: write mappings and `- item` lists across lines (`platform`, `trigger`, `depends_on`, `from_secret`, `tags`, `when`) — skip inline `{}`/`[]` flow syntax so diffs stay clean and nested secrets/anchors stay readable.

```yaml
# <Project> CI Pipeline（Drone CI + kaniko）
# ========================================
# 功能：单 pipeline 并行构建并推送各服务镜像至目标容器仓库。
#   - build-api：后端服务，复用 Dockerfile.backend，通过 MODULE 区分模块。
#   - build-frontend：前端构建，与后端并行。
# 触发条件：推送到 master 或打 tag 时触发。

steps:
  # 构建并推送 app-api 镜像（后端 API）；无外部依赖，与其他构建步骤并行。
  # 凭据：Drone secrets registry_username / registry_password。
  - name: build-api
    image: plugins/kaniko:1.13.7
```


### Run independent build steps in parallel and wire downstream steps with depends_on

Drone switches execution mode implicitly across whole pipeline:

- **Zero steps define `depends_on`** → all steps run **sequentially** in file order.
- **Any step defines `depends_on`** → whole pipeline enters **DAG mode**; every step without `depends_on` launches immediately in parallel after implicit `clone`.

Rules:

1. **With fan-in step** (archive upload, manifest check): independent builds (`build-<module>`) omit `depends_on` to run parallel; fan-in lists every upstream step in `depends_on`.
2. **Without fan-in step**: add `depends_on` listing `clone` on independent builds to trigger DAG parallelism instead of sequential run.
3. **Mode-switch audit**: when adding first `depends_on` to sequential pipeline, audit remaining steps — every step reading prior workspace output must declare its own `depends_on`.

**Example (semi-offline archive upload waiting on parallel Kaniko builds):**

```yaml
steps:
  - name: build-api
    image: plugins/kaniko:1.13.7
    settings:
      tar_path: /drone/src/dist/images/app-api-${DRONE_TAG:-latest}.tar
      # ...other kaniko settings
    when:
      event:
        - push
        - tag

  - name: build-frontend
    image: plugins/kaniko:1.13.7
    settings:
      tar_path: /drone/src/dist/images/app-frontend-${DRONE_TAG:-latest}.tar
      # ...other kaniko settings
    when:
      event:
        - push
        - tag

  # 汇总所有镜像归档与 deploy 产物并上传文件服务；依赖全部镜像构建完成
  - name: upload-artifacts
    image: python:3.13-alpine
    environment:
      FILE_BROWSER_URL: *FILE_BROWSER_URL
      FILE_BROWSER_USERNAME:
        from_secret: file_browser_username
      FILE_BROWSER_PASSWORD:
        from_secret: file_browser_password
    commands:
      - python3 deploy/scripts/upload-artifacts.py --directory dist/images
    depends_on:
      - build-api
      - build-frontend
    when:
      event:
        - push
        - tag
```


### Declare top-level platform explicitly in .drone.yml

Omitting `platform` defaults Drone to `linux/amd64`. On ARM64 runners, builds stall unscheduled or emit wrong-arch images passing CI and crashing on K8s startup with `exec format error`.

Declare top-level `platform` right after `name: default`. Team default: `linux/arm64`; override `arch` only per `deploy/README.md`.

```yaml
kind: pipeline
type: docker
name: default

platform:
  os: linux
  arch: arm64
```


### Scope both pipeline trigger (ref + event) and every step when.event explicitly

Pipeline `trigger` gates whether pipeline runs; step `when` gates which steps participate.

- **Omitting `trigger.ref`** builds and pushes every feature branch.
- **Omitting step `when.event`** re-runs all image builds and overwrites tags when `trigger.event` adds lightweight events (`promote`).

Enforce both layers:

1. **Top-level `trigger:`** declares `ref:` (`refs/heads/master`, `refs/tags/*`) and `event:` (`push`, `tag`; add `promote` only when promote steps exist).
2. **Every step** declares `when.event`; `promote` steps scope `when.target`; tag-bound prod deploys also scope `when.ref` to `refs/tags/*` (prevents promoting `:latest` branch builds) with `depends_on` listing `clone` to skip rebuilds.

```yaml
trigger:
  ref:
    - refs/heads/master
    - refs/tags/*
  event:
    - push
    - tag
    - promote

steps:
  - name: build-api
    when:
      event:
        - push
        - tag                     # promote does not rebuild images

  - name: deploy-prod
    depends_on:
      - clone
    when:
      event:
        - promote
      target:
        - prod                    # scope promote to explicit target
      ref:
        - refs/tags/*             # tag-bound prod deploy only
```

Drone `when:` fields AND-only (no OR per step); `drone/envsubst` omits `${var:+alt}`. Keep tag-only prod promote as one step; for branch promotes without extra build steps, push dual tags (`latest` + short commit SHA) + registry retention rules.


### Build container images with pinned plugins/kaniko

Build all Drone container images with `plugins/kaniko` (team default: `plugins/kaniko:1.13.7`). Rootless in-container build needs no `docker.sock` mount or privileged DinD. Never use `plugins/docker` or floating tags.

**Required settings per Kaniko step:**

- `image: *KANIKO_IMAGE` — pin patch version (default `plugins/kaniko:1.13.7`); air-gapped/internal CI mirrors preserving upstream path (`registry.example.com/lib/plugins/kaniko:1.13.7`) + ensures Runner pull access (`ci-build-inside-container`).
- `environment.DRONE_OUTPUT: *DRONE_OUTPUT` (`/tmp/drone-output` in `global-variables:`) — omitting crashes Kaniko with `open : no such file or directory`.
- `settings.context: .` — explicit build context.
- `settings.skip_tls_verify: true` — team default for internal registries; set `false` only if `deploy/README.md` requires verified CA.
- `settings.username` / `settings.password` via `from_secret`; `image`, `registry`, `repo`, `tags`, `dockerfile` via `global-variables:` anchors (`ci-anchor-repeated-values`).
- `settings.build_args` — pass `*BASE_REGISTRY_ARG` (`image-base-registry-arg`), `MODULE=<service>` for shared Dockerfiles, consumed language mirrors (`*NPM_REGISTRY_ARG`); add OS mirror only if Dockerfile installs OS packages from verified internal mirror (prefer zero OS downloads per `image-tz-explicit`).

**Correct:**

```yaml
- name: build-api
  image: *KANIKO_IMAGE
  environment:
    DRONE_OUTPUT: *DRONE_OUTPUT
  settings:
    registry: *DOCKER_REGISTRY
    repo: *REPO_API
    username:
      from_secret: registry_username
    password:
      from_secret: registry_password
    tags:
      - *DOCKER_TAG
    dockerfile: *DOCKERFILE_BACKEND
    context: .
    build_args:
      - *BASE_REGISTRY_ARG
      - MODULE=app-api
    skip_tls_verify: true
  when:
    event:
      - push
      - tag
```

**Optional semi-offline archive:** when `deploy/README.md` requires file-server/air-gapped delivery, add `tar_path: /drone/src/dist/images/<service>-${DRONE_TAG:-latest}.tar` under `settings:` and consume archives in downstream `depends_on` step (`ci-drone-dag-parallelism`).


### Derive CI push tags and deployment manifest tags from one strategy

CI chooses pushed tag; deployment manifests choose pulled tag. Both must follow one rule, else "build green, deploy green, old image running" — hardest failure class because every check stays green.

State rule in one line, enforce on both sides:

> Push to main branch -> `latest` (staging consumes); Git tag -> version number (prod consumes).

```yaml
# CI side
DOCKER_TAG: &DOCKER_TAG ${DRONE_TAG:-latest}
```

```yaml
# Deploy side (staging overlay)
images:
  - name: registry.internal/org/app
    newTag: latest            # matches CI: push writes latest

# Production overlay
images:
  - name: registry.internal/org/app
    newTag: 1.4.2             # matches CI: Git tag writes version
```

**Bump prod version tags via single release script**, never by hand across multiple files — missing one service becomes near-certain. Update Kustomize and Helm tracks together and document coupling.

## 6. Local Processes


### process-compose is the single entrypoint and starts docker compose first

Two start commands (`docker compose up -d`, then `process-compose up`) → someone runs only second: backend boots against absent DB, error points at connection pool instead of missing step. Agents especially run whatever last README line says.

`process-compose.yml` = sole entrypoint. First process brings deps up, waits until healthchecks pass; every app process gates on it.

```yaml
processes:
  deps:
    # --wait (implies -d) blocks until every service healthcheck passes (rule compose-healthcheck-start-period);
    # --wait-timeout turns a dependency that never gets healthy into a failure instead of a hang
    command: "docker compose up --wait --wait-timeout 180"
    availability:
      restart: "no"          # one-shot (rule proc-oneshot-restart-no)

  backend:
    command: "./mvnw spring-boot:run"
    depends_on:
      deps:
        condition: process_completed_successfully
```

```bash
process-compose -u .process-compose.sock up -D      # whole stack, detached; -u avoids default port 9876 collision
process-compose -u .process-compose.sock down       # app processes only; dependency containers keep running
docker compose down                                 # stop dependencies explicitly (never -v unless resetting data)
```

Deps stay long-lived: `deps` defines no `shutdown` command, so `process-compose down` keeps containers and data alive for fast next `up`. `--wait` treats service without `healthcheck` as ready on container start; give every default service a healthcheck.


### Enforce error-prone startup prerequisites with a guard process instead of docs

Prerequisites failing far from root cause (missing build profile → runtime DB protocol mismatch; wrong JDK → cryptic compile error) get skipped in READMEs. Encode as **front-of-chain guard process** failing fast with clear fix.

```yaml
processes:
  profile-guard:
    command: "bash ./scripts/local-startup-guard.sh"
    availability:
      restart: "no"

  build-common:
    depends_on:
      profile-guard:
        condition: process_completed_successfully
```

Guard script must return clear exit code (`0` pass / non-zero block) and print **exact fix command**, not symptom only.

Guard automatable, easy-to-forget prerequisites (required build flags, tool versions, running deps, mandatory env vars); skip conditions already failing fast on their own.


### Inherit the launching shell environment; omit machine-local paths

`process-compose.yml` is Git-tracked and shared. Hardcoding `JAVA_HOME: ${HOME}/.sdkman/candidates/java/21.0.1` breaks other installers/patch versions and invites accidental commits of local edits.

`process-compose` inherits launching shell env; leave toolchain version selection to shell (`sdkman`, `nvm`, `asdf`, `direnv`).

**Wrong:**

```yaml
processes:
  app:
    environment:
      - "JAVA_HOME=${HOME}/.sdkman/candidates/java/21.0.5-tem"
```

**Right (state version requirement in header comment; enforce via guard process if needed):**

```yaml
# JDK note: backend requires JDK 21. process-compose inherits the launching shell env;
# ensure JDK 21 is active before running `process-compose -u .process-compose.sock up -D`.
# Never hardcode JAVA_HOME so this file stays portable across machines and installers.
```

Use `environment` only for **machine-independent constants** (feature flags, fixed local weak passwords, mock credentials). Test every line: **does this hold on another machine?**


### Set `restart: "no"` on one-shot processes and gate dependents on `process_completed_successfully`

`process-compose.yml` mixes long-running services with one-shot prerequisites (compiling shared modules, migrations, env checks). Default restart treats clean exit as crash and loops one-shot tasks forever, pegging CPU while looking "still starting".

```yaml
processes:
  build-common:
    command: "./mvnw -pl common install"
    availability:
      restart: "no"        # one-shot task: do not restart after clean exit

  app:
    command: "./mvnw -pl app spring-boot:run"
    depends_on:
      build-common:
        condition: process_completed_successfully
    availability:
      restart: on_failure  # long-running service: restart on crash only
```

Use `process_completed_successfully` (waits for exit 0); `process_started` releases dependents at spawn before build completes.

Use `on_failure` over `always` for long-running services — `always` restarts processes stopped intentionally during debugging.


### process-compose uses unix domain socket to prevent port conflicts

`process-compose` binds REST API to TCP port 9876 by default; concurrent projects fail startup:

`FTL start http server on localhost:9876 failed error="listen tcp 127.0.0.1:9876: bind: address already in use"`

Detached mode (`-D`) exits 0 while background daemon crashes, making stack look started.

Bind each project to fixed local Unix domain socket via `-u` (or `PC_SOCKET_PATH=.process-compose.sock` in shell / `.envrc`):

```bash
process-compose -u .process-compose.sock up -D      # start stack detached
process-compose -u .process-compose.sock down       # stop stack
process-compose -u .process-compose.sock process list
```

**Ignore runtime socket files in `.gitignore`** (ephemeral local endpoints):

```gitignore
*.sock
```

Always pass explicit fixed path (`-u` or `PC_SOCKET_PATH`): avoid `--no-server` (breaks IPC `down`, `attach`, `process restart`) and bare `-U` (creates `/tmp/process-compose-<pid>.sock` with client PID so later `process-compose -U down` misses socket).

