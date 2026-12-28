---
title: Copy dependency manifests and install before copying source code
impact: HIGH
impactDescription: Wrong COPY order invalidates the dependency cache on every source edit
tags: image, dockerfile, cache, build-speed
---

## Copy dependency manifests and install before copying source code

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
