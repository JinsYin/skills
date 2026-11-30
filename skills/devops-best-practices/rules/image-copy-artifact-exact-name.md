---
title: COPY build artifacts by exact filename instead of globs
impact: MEDIUM
impactDescription: Unmatched globs fail on the last layer after wasting the entire build
tags: image, dockerfile, copy, artifact
---

## COPY build artifacts by exact filename instead of globs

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
