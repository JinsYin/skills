# Security Scan Remediation

Pre-launch SAST, DAST, website, and dependency scan triage (Corax, Mingjian/明鉴, ZAP, SCA). Verify scan counts, scope, and layer ownership before code edits; harden without breaking app features; hand off out-of-repo controls with probe proof.

## 1. Audit report & scan scope

1. **Separate real counts from rule catalogs.** Summary PDFs/tables (e.g., Corax) print 400+ rules including zero-count High/Medium rows. Sum non-zero findings by severity before claiming release blockers.
2. **Check scope pollution against Git.** Compare reported file count, LOC, language, and hit signatures against `git ls-files`. Large mismatches or vendor-only hits (`jQuery`, `i18next`, hundreds of `fs`/`path` calls in TS/API repo) indicate `node_modules`, `dist`, or wrong dirs entered offline scan — or JS ruleset ran on TypeScript.
3. **Flag non-actionable exports.** Summary exports lacking `file:line` and taint traces cannot locate defects; request detailed export or clean rescan from `git archive --format=tar.gz -o src-clean.tar.gz HEAD` with matching language ruleset.
4. **Cross-check tracked source on High/Medium classes.** On noisy/misconfigured SAST, run targeted greps on tracked source (SQL interpolation, auth guards, outbound fetches/SSRF, redirects, `dangerouslySetInnerHTML`, uploads, `child_process`) to confirm posture before reporting clean.

Done when every finding classified as real, zero-count catalog row, scope-pollution noise, or unlocated summary entry.

## 2. Production dependency audit (SCA)

SAST misses transitive CVEs even when scanning `node_modules`. Run package manager prod audit (`pnpm audit --prod --audit-level=moderate`, `npm audit --omit=dev`, or JVM/Python equivalent):

- **Triage by production reachability.** Separate runtime deps shipped in prod images from `devDependencies` (test runners, migration CLIs, dev servers).
- **Fix pinned runtime transitives surgically.** Apply narrow parent-scoped override (e.g., `pnpm.overrides["<parent>><pkg>"]` within same major), verify frozen-lockfile install, run focused library tests.
- **Document unreachable dev-only CVEs.** Record why `devDependencies` never enter prod images instead of risky major test-framework upgrades during release crunch.

Done when prod runtime audit exits 0 on gated severities (or every deferral has reachability evidence) and regression tests pass.

## 3. Map traffic path & interview boundaries

Trace production path before promising repo fixes:

`Client / Scanner → Cloud LB / WAF → Cluster Ingress Controller → Container Nginx / App`

Classify every finding to one owner:

| Owner | Typical findings | Repo edits alone clear external re-scan? |
|---|---|---|
| `repo` | Dependency CVEs, app/Nginx security headers, Express `X-Powered-By`, app/container timeouts, Ingress annotations | Yes |
| `cluster-controller` | Ingress Controller global `client-header-timeout`, `client-body-timeout`, `keep-alive` | No — cluster `ConfigMap` update |
| `cloud-lb` | Edge-terminated Slow HTTP DoS (LB holds connection before forwarding), TLS cipher suites, LB `Server` banner (e.g., `Server: elb`) | **No** — state honestly; LB change |
| `host-os` | Host SSH/OS package CVEs (e.g., TCP 22 OpenSSH version matches) | No — ops OS patching |
| `scanner-artifact` | `Clear-Site-Data` on `/`, duplicate-counted headers, deprecated IE/Flash headers, misspelled headers (`Permission-Policy` vs `Permissions-Policy`) | Explain or safe compat only |

Interview user interactively (one decision at a time) before planning edits:
1. **Release gate criteria** — reports/severities blocking launch (Medium/High only vs. Low headers and prod SCA).
2. **Operational authority** — layers user changes directly (repo only, repo + cluster Ingress Controller, or cloud LB/WAF).
3. **Header stance** — zero-finding scanner compat (include harmless legacy headers) vs. modern OWASP headers only; CSP enforce vs. `Report-Only`.

Done when user confirms release gates, owned layers, header stance, and out-of-scope items.

## 4. Coordinate cross-layer hardening

Apply layer-specific rules:

- **Frontend container Nginx** (`server_tokens off`, slow-HTTP timeouts + `keepalive_time`, SPA-safe headers, `add_header` child-`location` inheritance pitfall): `rules/image-nginx-http-hardening.md`.
- **Kubernetes Ingress & dual-track parity** (`limit-connections`, `proxy-*-timeout`, controller `ConfigMap` vs. `configuration-snippet`, upstream LB boundary): `rules/deploy-ingress-nginx.md`, `rules/deploy-kustomize-helm-parity.md`.
- **Backend API** (banner removal, slow-request timeouts, API headers, logout-only `Clear-Site-Data`, per-route OAuth/SSO `Referrer-Policy` override): matched backend `*-best-practices` skill (e.g., `nestjs-best-practices` → `rules/stack-http-hardening.md`).

Cross-layer checks before editing:
- Audit frontend DOM (`blob:` `<iframe>` PDF previews, `data:image` previews, inline `style={{...}}`) before enforcing CSP to preserve previews and auth flows.
- Align slow-HTTP timeouts end to end while preserving upload and streaming download budgets.
- Emit standard plural `Permissions-Policy`; document scanner typos (e.g., `Permission-Policy`) as objections unless user requests compat.

Done when unit/HTTP tests, real container Nginx header smoke tests across all routes, `k8s-parity.py`, and browser DevTools checks (zero CSP violations on previews, login, logout) pass.

## 5. Deliver remediation & handoff runbook

Write single runbook alongside scan reports (e.g., `remediation-plan.md`):

1. **Repo changes & test evidence** mapped 1-to-1 to scan items.
2. **Cluster Ingress Controller `ConfigMap` patch** (when user owns cluster layer) with shared-cluster impact note.
3. **Copy-ready verification commands**:
   - Short stdlib Python slow-header probe (sends partial HTTP headers without closing `\r\n\r\n`, prints elapsed disconnect seconds) targeting internal Ingress and public HTTPS URL — proves in ~15s whether 190s hang lives in Ingress or cloud LB.
   - `curl -sI` checks across `/`, static assets, API, auth redirect, and logout endpoints.
4. **Cloud LB / Ops handoff list** (listener timeouts, TLS AEAD/GCM cipher policy, `Server` banner suppression) for layers outside user control.
5. **Scanner objections & exemptions** (scope-pollution stats + `git archive` clean rescan command, invalid/duplicate/deprecated DAST checks, unreachable dev-dependency CVEs).

Done when reviewer or ops engineer can run every out-of-repo action and verify closure from runbook alone.
