---
title: "Set restart: \"no\" on one-shot processes and gate dependents on process_completed_successfully"
impact: HIGH
impactDescription: Default restart policy loops build and migration steps forever after exiting 0
tags: proc, process-compose, lifecycle
---

## Set `restart: "no"` on one-shot processes and gate dependents on `process_completed_successfully`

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
