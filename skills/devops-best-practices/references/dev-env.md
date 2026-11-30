# Dev Env: Create or Backfill

Local dev env = root `docker-compose.yml` (long-lived stateful deps: DB, cache, MQ, object store) + root `process-compose.yml` (dev processes: backend, frontend, workers, one-shot build/migrate steps). `process-compose -u .process-compose.sock up -D` = sole start command (rules `proc-deps-via-compose-wait`, `proc-uds-socket-path`). Ignore runtime `*.sock` in `.gitignore`.

## When

- **Create**: current task adds project's first dep service → create both files (with every existing runnable process) in same change; no separate prompt.
- **Backfill**: project has deps or runnable processes but lacks either file (signs: README run steps, `scripts/*.sh` launchers, app config pointing at `localhost:5432`, `dev` script in `package.json`).
  - Noticed starting workflow step or task running app → steps 1–5, ask at step 3.
  - User asked for dev env directly → steps 1, 2, 4, 5 (request answers step 3).

## Backfill

1. **Detect.** Check root `docker-compose.yml`/`compose.yaml` and `process-compose.yml`. Both present → skip backfill; note rule deviations (e.g., two start commands) in plan as optional alignment, not blocker.
2. **Inventory from evidence.** Cite source file on every row:
   - Deps: datasource/cache/MQ/S3 URLs in app config (`application*.yml`, `.env.example`, `config/*`), driver deps (`pom.xml`, `package.json`), compose files under other names, README run steps.
   - Processes: runnable modules (Spring Boot plugins, `package.json` `dev`/`start` scripts, workers), prerequisite build steps (e.g., `mvn install` of shared module), ports from config.
   - Unknown image version or port → ask.
3. **Present plan, then ask.** Show:

   | Dep | Image:tag | Host port | Healthcheck | Evidence |
   |---|---|---|---|---|

   | Process | Command | Port | depends_on | Evidence |
   |---|---|---|---|---|

   plus files to create (`docker-compose.yml`, `process-compose.yml`, `.env.example`, `.gitignore` with `*.sock`), docs with updated run steps (README, `CLAUDE.md` run section), cold-start check below. Ask: **backfill first, or skip and continue**; wait before writing files. Skip → resume original task; answer stands for session.
4. **Implement**: inside workflow via quick path (named by convention), else directly; read `compose-*` and `proc-*` rules first.
5. **Verify from cold**, then commit backfill alone:

   ```bash
   docker compose config -q
   process-compose -u .process-compose.sock up -D
   # poll every process port / health endpoint until it answers, then:
   process-compose -u .process-compose.sock down
   ```

Done when every process port/health endpoint answers from cold start and backfill commits cleanly.

## Skeletons

```yaml
# docker-compose.yml
# Default: postgres + redis. Optional: --profile mq (rabbitmq). Ports/tags via .env (see .env.example).
# Every env var MUST provide a default value (${VAR:-default}); never use ${VAR:?err} or ${VAR?err}.
services:
  postgres:
    image: ${DOCKER_REGISTRY_MIRROR:-docker.m.daocloud.io}/library/postgres:${POSTGRES_TAG:-16}
    ports: ["${POSTGRES_HOST_PORT:-5432}:5432"]
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: CHANGE_ME
      POSTGRES_DB: app
    volumes: ["./docker/postgres/data:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app -d app"]
      interval: 5s
      retries: 20
      start_period: 30s
```

```yaml
# process-compose.yml — the only start command: process-compose -u .process-compose.sock up -D
version: "0.5"
processes:
  deps:
    command: "docker compose up --wait --wait-timeout 180"
    availability:
      restart: "no"
  backend:
    command: "./mvnw spring-boot:run"
    depends_on:
      deps:
        condition: process_completed_successfully
    readiness_probe:
      http_get: { host: 127.0.0.1, port: 8080, path: /actuator/health }
  frontend:
    command: "pnpm dev"
    working_dir: "./frontend"
    depends_on:
      backend:
        condition: process_healthy
```
