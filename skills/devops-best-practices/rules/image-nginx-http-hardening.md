---
title: Harden frontend Nginx against slow HTTP attacks and missing security headers
impact: CRITICAL
impactDescription: Default Nginx timeouts allow 180s+ slow-HTTP DoS hangs; child location add_header silently drops every server-level security header
tags: image, nginx, security, headers, csp, slowloris
---

## Harden frontend Nginx against slow HTTP attacks and missing security headers

Container Nginx serving SPA static bundles ships with permissive 60s read timeouts and zero security response headers, failing pre-launch DAST scans on Slow HTTP DoS and missing headers.

**Slow-HTTP & fingerprint baseline (`http` block):**

- Set `server_tokens off;` to suppress version banners.
- Bound slow requests and total connection lifetime: `client_header_timeout 10s;`, `client_body_timeout 10s;`, `send_timeout 15s;`, `keepalive_timeout 30s;`, `keepalive_time 60s;` (Nginx 1.19.10+ caps trickle-byte keep-alive renewal), `reset_timedout_connection on;`, `client_max_body_size 1m;`.

**SPA-safe security headers (`always` on every response):**

- `X-Frame-Options "SAMEORIGIN"`: avoid `DENY` when app previews PDFs in same-origin `blob:` `<iframe>`.
- `Content-Security-Policy`: match actual app needs — e.g. allow `style-src 'self' 'unsafe-inline'` if components set inline `style`, `img-src 'self' data: blob:` for converted DOCX/image previews, `frame-src 'self' blob:` for PDF previews, `frame-ancestors 'self'`, `base-uri 'self'`, `form-action 'self'`.
- `Strict-Transport-Security "max-age=31536000"`: omit `includeSubDomains` unless every sibling subdomain serves HTTPS permanently.
- `X-Content-Type-Options "nosniff"`, `Referrer-Policy "strict-origin-when-cross-origin"`, `Cross-Origin-Opener-Policy "same-origin"`, `Cross-Origin-Resource-Policy "same-origin"`, standard plural `Permissions-Policy "camera=(), microphone=(), geolocation=()"`.
- Add legacy scan-compat headers (`X-Permitted-Cross-Domain-Policies "none"`, `X-Download-Options "noopen"`, `X-XSS-Protection "1; mode=block"`) only when compliance scanners require zero-finding sweeps.
- Keep `Clear-Site-Data` strictly on backend logout endpoints — never on `/` or static Nginx (wipes sessions on every page load).

**Silent pitfall — `add_header` inheritance:** declaring any `add_header` (such as `Cache-Control`) inside a `location` block silently discards **all** `server`-level `add_header` directives.

**Wrong (`location` `Cache-Control` drops every `server` security header):**

```nginx
server {
  add_header X-Frame-Options "SAMEORIGIN" always;
  add_header X-Content-Type-Options "nosniff" always;

  location = /index.html {
    add_header Cache-Control "no-cache" always; # drops X-Frame-Options and X-Content-Type-Options!
  }
}
```

**Right (keep `nginx.conf` self-contained or include shared snippet in every `location` with `add_header`):**

```nginx
http {
  server_tokens off;
  client_header_timeout 10s;
  client_body_timeout 10s;
  send_timeout 15s;
  keepalive_timeout 30s;
  keepalive_time 60s;
  reset_timedout_connection on;
  client_max_body_size 1m;

  server {
    listen 8080;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    # ...remaining security headers...

    location = /index.html {
      add_header Cache-Control "no-cache" always;
      add_header X-Frame-Options "SAMEORIGIN" always;
      add_header X-Content-Type-Options "nosniff" always;
      # repeat full security header block here and in location /assets/
    }
  }
}
```

Verify with real `nginx` container smoke test across `/`, `/index.html`, and `/assets/*` that every route returns both `Cache-Control` and all security headers.
