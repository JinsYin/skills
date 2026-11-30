---
title: process-compose uses unix domain socket to prevent port conflicts
impact: MEDIUM
impactDescription: default port 9876 conflicts across concurrent projects and crashes background daemon silently
tags: proc, process-compose, socket, uds, port-conflict
---

## process-compose uses unix domain socket to prevent port conflicts

`process-compose` binds REST API to TCP port 9876 by default; concurrent projects fail startup:

`FTL start http server on localhost:9876 failed error="listen tcp 127.0.0.1:9876: bind: address already in use"`

Detached mode (`-D`) exits 0 while background daemon crashes, making stack look started.

Bind each project to fixed local Unix domain socket via `-u` (or `PC_SOCKET_PATH=.process-compose.sock` in shell / `.envrc`):

```bash
process-compose -u .process-compose.sock up -D      # start stack detached
process-compose -u .process-compose.sock down       # stop stack
process-compose -u .process-compose.sock process list
```

**Ignore runtime socket files in `.gitignore`** (ephemeral local endpoints):

```gitignore
*.sock
```

Always pass explicit fixed path (`-u` or `PC_SOCKET_PATH`): avoid `--no-server` (breaks IPC `down`, `attach`, `process restart`) and bare `-U` (creates `/tmp/process-compose-<pid>.sock` with client PID so later `process-compose -U down` misses socket).
