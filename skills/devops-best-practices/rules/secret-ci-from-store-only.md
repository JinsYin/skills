---
title: Read CI credentials only from the secret store, never inline in YAML
impact: CRITICAL
impactDescription: Pipeline files are committed to Git and logs are team-visible; plaintext credentials leak immediately
tags: secret, ci, credentials
---

## Read CI credentials only from the secret store, never inline in YAML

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
