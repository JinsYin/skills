---
title: process-compose is the single entrypoint and starts docker compose first
impact: MEDIUM
impactDescription: two start commands → people and agents start app before deps healthy, then debug connection errors
tags: proc, process-compose, docker-compose, entrypoint
---

## process-compose is the single entrypoint and starts docker compose first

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
