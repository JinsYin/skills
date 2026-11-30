---
title: Exec-form ENTRYPOINT does not expand environment variables
impact: HIGH
impactDescription: Injected variables such as JAVA_OPTS are silently ignored with no error
tags: image, dockerfile, entrypoint, env
---

## Exec-form ENTRYPOINT does not expand environment variables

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
