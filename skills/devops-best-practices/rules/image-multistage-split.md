---
title: Split build and runtime stages so runner carries only the runtime
impact: CRITICAL
impactDescription: Single-stage images ship compilers, source code, and private registry credentials into production
tags: image, dockerfile, multistage, security
---

## Split build and runtime stages so runner carries only the runtime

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
