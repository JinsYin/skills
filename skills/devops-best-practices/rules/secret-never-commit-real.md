---
title: Commit example templates only and gitignore real credentials
impact: CRITICAL
impactDescription: Committed credentials remain permanently retrievable in Git history even after deletion
tags: secret, git, credentials, security
---

## Commit example templates only and gitignore real credentials

Never commit real credentials. Deleting in later commit leaves them forever in `git log -p`, clones, and forks — treat any committed secret as leaked and rotate immediately.

Block entry in `.gitignore`:

```gitignore
# Real credential files — never commit
deploy/k8s/overlays/*/secret.yaml
deploy/release/systemd/*.env
.env

# Templates MUST be committed so operators know every required key
!deploy/k8s/base/secret.example.yaml
!.env.example
```

Keep templates and real files paired: templates live in Git with every required key and placeholder; real files stay gitignored and filled locally by operator.

**Update both files when adding sensitive key.** Editing real file alone omits key for next deployer, causing silent runtime failure instead of startup error.
