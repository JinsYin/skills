---
title: Make placeholder values unmistakably fake so they cannot ship to production
impact: HIGH
impactDescription: Realistic-looking placeholders pass startup checks and reach production silently
tags: secret, placeholder, config
---

## Make placeholder values unmistakably fake so they cannot ship to production

Placeholders like `password123`, `test-key`, or `changeme` look real — deployers skip them and ship to prod without failing startup, silently neutering encryption, signing, or auth.

Placeholders must be unmistakably fake at glance and grep-able.

**Wrong:**

```yaml
APP_CRYPTO_SM4_KEY: "0123456789abcdef"    # looks like a valid hex key
DB_PASSWORD: "password"
```

**Right:**

```yaml
APP_CRYPTO_SM4_KEY: "CHANGE_ME"
DB_PASSWORD: "CHANGE_ME"
```

Enforce in go-live checklist:

```bash
grep -rn 'CHANGE_ME' deploy/ && echo "Unreplaced CHANGE_ME placeholder found" && exit 1
```

**Local dev exception:** Fixed weak passwords strictly for local dev may be pre-filled with inline "local dev only" comment if file never reused elsewhere.
