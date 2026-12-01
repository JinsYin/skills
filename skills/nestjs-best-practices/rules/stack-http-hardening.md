---
title: Harden Express fingerprint, Node HTTP timeouts, and API security headers
impact: HIGH
impactDescription: Default Express sends X-Powered-By and Node 24 leaves a 300s requestTimeout, failing pre-launch DAST scans and risking slow-HTTP exhaustion
tags: stack, http, security, headers, timeouts
---

## Harden Express fingerprint, Node HTTP timeouts, and API security headers

Keep HTTP hardening in the shared bootstrap helper (`configureHttpApp`) rather than only `main.ts` so Supertest suites verify production headers without adding extra dependencies such as `helmet`.

**1. Remove Express banner and emit API security headers:**

- Call `app.getHttpAdapter().getInstance().disable?.('x-powered-by')` to drop `X-Powered-By: Express`.
- Set baseline headers in a lightweight middleware before route handlers so auth redirect routes (e.g. OAuth/SSO `/start`, `/callback`) can override `Referrer-Policy` to `no-referrer`:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: SAMEORIGIN`
  - `Strict-Transport-Security: max-age=31536000` (omit `includeSubDomains` unless every sibling subdomain serves HTTPS permanently)
  - `Content-Security-Policy: default-src 'none'; frame-ancestors 'self'` (API returns JSON, redirects, or binary downloads; frontend previews fetch blobs rather than framing `/api`)
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Cross-Origin-Opener-Policy: same-origin`
  - `Cross-Origin-Resource-Policy: same-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()` (standard plural header name)
  - Optional compliance-scanner headers when required: `X-Permitted-Cross-Domain-Policies: none`, `X-Download-Options: noopen`, `X-XSS-Protection: 1; mode=block`
- Emit `Clear-Site-Data: "cache", "cookies", "storage"` strictly on logout routes — never globally, or every request clears active sessions.

**2. Bound Node `http.Server` slow-request timeouts:**

Node 24 defaults `headersTimeout` to `60_000` ms, `requestTimeout` to `300_000` ms (5 min), and `connectionsCheckingInterval` to `30_000` ms. Tighten all of them before `app.listen(...)` while preserving `connectionsCheckingInterval < headersTimeout`, `keepAliveTimeout < headersTimeout <= requestTimeout` to fire `headersTimeout` promptly and prevent keep-alive socket reuse races (`keepAliveTimeout` also stays below upstream Ingress keep-alive):

```ts
export function configureHttpServerTimeouts(server: {
  keepAliveTimeout: number;
  headersTimeout: number;
  requestTimeout: number;
  connectionsCheckingInterval?: number;
}) {
  server.keepAliveTimeout = 10_000;
  server.headersTimeout = 15_000;
  // Bounds incoming request headers + body only; does not abort long streaming downloads.
  server.requestTimeout = 60_000;
  // Node 24 defaults connectionsCheckingInterval to 30_000ms; tighten before listen() so 15s headersTimeout fires promptly.
  server.connectionsCheckingInterval = 5_000;
}
```

Size `requestTimeout` for legitimate slow-link uploads (e.g. 60s covers 10 MB uploads). Note: when a cloud LB or Nginx Ingress sits in front of NestJS, client slow-HTTP connections terminate upstream first — coordinate Ingress/LB timeouts alongside server hardening.
