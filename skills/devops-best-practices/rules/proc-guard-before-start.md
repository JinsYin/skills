---
title: Enforce error-prone startup prerequisites with a guard process instead of docs
impact: MEDIUM
impactDescription: Documented prerequisites are forgotten and surface far from the root cause
tags: proc, process-compose, guard, dx
---

## Enforce error-prone startup prerequisites with a guard process instead of docs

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
