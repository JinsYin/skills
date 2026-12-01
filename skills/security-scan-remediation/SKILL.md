---
name: security-scan-remediation
description: "Triage and remediate pre-launch SAST, DAST, website, and dependency security scan reports (Corax, Mingjian/明鉴, ZAP, SCA). Use whenever the user shares a code scan, website vulnerability report, pentest/漏扫/代码扫描/安全整改 request, Slow HTTP DoS or missing security header findings, or asks whether repo edits can clear Medium/High release gates. Not for writing new auth/crypto features from scratch."
license: MIT
metadata:
  author: JinsYin
  version: "1.0.0"
---

# Security Scan Remediation

Verify scan validity first, trace the real network boundary second, harden safely without breaking app features third, and hand off out-of-repo controls with probe proof. Never touch business code until scan counts, scope, and layer ownership are verified.

## 1. Audit report & scan scope first

Before proposing any code edit, verify what the scanner actually measured:

1. **Separate real counts from full rule catalogs.** Summary PDFs/tables (e.g. Corax) often print 400+ rules including zero-count High/Medium rows. Sum non-zero findings by severity before claiming Medium/High blockers exist.
2. **Check scope pollution against Git.** Compare reported file count, LOC, language, and hit signatures against `git ls-files`. Huge mismatches or vendor-only hits (`jQuery`, `i18next`, hundreds of `fs`/`path` calls in a TS/API repo) indicate `node_modules`, `dist`, or wrong directories entered an offline scan — or a JS ruleset ran on TypeScript.
3. **Flag non-actionable exports.** Summary exports lacking `file:line` and taint traces cannot locate real defects; request detailed export or a clean rescan from `git archive --format=tar.gz -o src-clean.tar.gz HEAD` with the matching language ruleset.
4. **Cross-check source against High/Medium classes.** When a SAST scan is noisy or misconfigured, run targeted greps on tracked source (SQL interpolation, auth guards, outbound fetches/SSRF, redirects, `dangerouslySetInnerHTML`, uploads, `child_process`) to confirm real codebase posture before reporting clean.

Done when every finding is verified as real, zero-count catalog row, scope-pollution noise, or unlocated summary entry.

## 2. Run production dependency audit (SCA)

SAST tools miss transitive dependency CVEs even when they scan `node_modules`. Run the package manager's production-scoped native audit (`pnpm audit --prod --audit-level=moderate`, `npm audit --omit=dev`, or JVM/Python equivalent):

- **Triage by production reachability.** Separate runtime dependencies shipped in prod images from `devDependencies` (test runners, migration CLIs, dev servers).
- **Fix pinned runtime transitives surgically.** When a direct dependency pins a vulnerable transitive version, apply a narrow parent-scoped override (e.g. `pnpm.overrides["<parent>><pkg>"]` within the same major version), verify lockfile frozen install, and run focused unit/integration tests for that library.
- **Document unreachable dev-only CVEs.** Record why `devDependencies` do not enter production images instead of forcing risky major test-framework upgrades during a release crunch.

Done when production runtime audit exits 0 on gated severities (or every deferral has reachability evidence) and regression tests pass.

## 3. Map full traffic path & interview boundaries

Trace the actual production path before promising what repo edits can fix:

`Client / Scanner → Cloud LB / WAF → Cluster Ingress Controller → Container Nginx / App`

Classify every finding into one owner:

| Owner | Typical findings | Can repo edits alone clear external re-scan? |
|---|---|---|
| `repo` | Dependency CVEs, app/Nginx security headers, Express `X-Powered-By`, app/container timeouts, Ingress annotations | Yes |
| `cluster-controller` | Ingress Controller global `client-header-timeout`, `client-body-timeout`, `keep-alive` | No — requires cluster ConfigMap update |
| `cloud-lb` | Edge-terminated Slow HTTP DoS (when LB holds connection before forwarding), TLS cipher suites, LB `Server` banner (e.g. `Server: elb`) | **No** — state honestly; requires LB change |
| `host-os` | Host SSH/OS package CVEs (e.g. TCP 22 OpenSSH version matches) | No — ops OS patching |
| `scanner-artifact` | `Clear-Site-Data` reported on `/`, duplicate-counted headers, deprecated IE/Flash headers, misspelled header names (`Permission-Policy` vs `Permissions-Policy`) | Explain or apply safe compat only |

Interview the user interactively (one decision at a time) on three points before planning edits:
1. **Release gate criteria** — which reports/severities block launch (Medium/High only vs. also Low headers and prod SCA).
2. **Operational authority** — which layers the user can change directly (repo only, repo + cluster Ingress Controller, or also cloud LB/WAF).
3. **Header stance** — zero-finding scanner compatibility (include harmless legacy headers) vs. modern OWASP headers only; CSP enforce vs. `Report-Only`.

Done when scope, layer ownership, and explicit out-of-scope items are confirmed.

## 4. Harden safely without breaking features

Verify every control against real app behavior before editing:

- **Never put `Clear-Site-Data` on `/` or global middleware.** That clears cookies/storage on every page load and logs users out; attach `Clear-Site-Data: "cache", "cookies", "storage"` strictly to logout endpoints.
- **Keep `X-Frame-Options: SAMEORIGIN` and fit CSP to real DOM usage.** Audit the frontend for `blob:` `<iframe>` PDF previews, `data:image` previews, and inline `style={{...}}` before enforcing CSP (`frame-src 'self' blob:`, `img-src 'self' data: blob:`, `style-src 'self' 'unsafe-inline'` only where verified); never blindly paste `DENY` or bare `default-src 'self'`.
- **Omit HSTS `includeSubDomains`** unless every sibling subdomain permanently serves HTTPS.
- **Emit standard plural `Permissions-Policy`.** Document scanner typos (e.g. `Permission-Policy`) rather than emitting non-standard headers unless explicitly requested.
- **Avoid Nginx `add_header` inheritance traps.** Any child `location` declaring `add_header` (such as `Cache-Control` on `/assets/` or `= /index.html`) silently drops all `server`-level security headers — repeat security headers in every such `location` and verify with a real Nginx container test across all routes.
- **Coordinate slow-HTTP timeouts across layers.** On Ingress, prefer standard annotations (`limit-connections`, `proxy-connect-timeout`, `proxy-send-timeout`) and keep Kustomize/Helm in parity; avoid `configuration-snippet` where clusters block snippets. On container Nginx, set `client_header_timeout`, `client_body_timeout`, `send_timeout`, `keepalive_time`, `reset_timedout_connection on`. On Node/backend servers, maintain `keepAliveTimeout < headersTimeout <= requestTimeout` (plus `connectionsCheckingInterval < headersTimeout` on Node 24+) and preserve upload/streaming download budgets.
- **Keep per-route stricter headers intact.** Place global header middleware before controllers so OAuth/SSO redirect routes can override `Referrer-Policy` to `no-referrer`.

Done when unit tests, real container header tests, IaC parity checks, and browser DevTools checks (zero CSP violations on previews/login/logout) pass.

## 5. Deliver remediation & handoff runbook

Write a single runbook alongside the scan reports (e.g. `remediation-plan.md`) containing:

1. **Repo changes & test evidence** mapped 1-to-1 to scan items.
2. **Cluster Ingress Controller ConfigMap patch** (when user owns cluster layer) with shared-cluster impact note.
3. **Copy-ready verification commands**:
   - A short stdlib Python slow-header probe (sends partial HTTP headers without closing `\r\n\r\n` and prints elapsed disconnect seconds) targeting both internal Ingress and public HTTPS URL — proves in ~15s whether a 190s hang lives in Ingress or cloud LB.
   - `curl -sI` checks across `/`, static assets, API, auth redirect, and logout endpoints.
4. **Cloud LB / Ops handoff list** (exact listener timeouts, TLS AEAD/GCM cipher policy, `Server` header suppression) for layers outside user control.
5. **Scanner objections & exemptions** (scope-pollution stats + `git archive` clean rescan command, invalid/duplicate/deprecated DAST checks, unreachable dev-dependency CVEs).

Done when a reviewer or ops engineer can execute every remaining out-of-repo action and verify closure from the runbook alone.
