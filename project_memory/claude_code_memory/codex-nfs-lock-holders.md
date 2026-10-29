---
name: codex-nfs-lock-holders
description: "Codex app-server fails when anything on another node holds ~/.codex; the VS Code ChatGPT extension is a likely culprit, not just a second tunnel job"
metadata:
  node_type: memory
  type: project
  originSessionId: 12bcba2f-73c8-43f0-8eda-691dd1695432
  modified: 2026-09-24T19:59:31.085Z
---

`codex remote-control start` failing with "app server did not become ready" is
almost always a **cross-node NFS lock on `~/.codex`**, not corruption.

Read the pattern from `codex-run doctor`:

- **All** SQLite databases report `locking protocol` (state, logs, goals,
  memories) → a live lock is held from another node. Find and stop the holder;
  no database should be moved aside.
- **Only some** databases report it (2026-09-17: logs and queue, while state was
  fine) → genuinely damaged files. Codex's own remedy applies: rename them plus
  their `-wal`/`-shm` aside and let it rebuild.

Holders seen so far:

1. A second `tunnel_cpu*` job running codex on another node (the case recorded in
   revampp's `reference_remote_tunnel_script.md`).
2. **The VS Code ChatGPT extension**, 2026-09-24 — `~/.vscode-server/extensions/
   openai.chatgpt-*/bin/*/codex` on the node VS Code was attached to. This is not
   covered by the "check for a second tunnel job" advice and was the actual cause
   that day. It will restart itself when VS Code next uses it and reclaim the
   lock.

3. **A harness node that hit `NODE_FAIL`** (htc-n27, 2026-10-17). The node
   rebooted (check `scontrol show node`'s `BootTime`), yet NFS kept its locks,
   and not only on `~/.codex`: the Tailscale `session.lock` and OpenCode's
   `opencode.db` were stuck too. Here "only some databases locked" meant
   **stale locks, not damage**. The fix was to move the locked files aside;
   for `opencode.db`, move it aside and copy it back to keep the history.
   Details: llm-serving `documentation/10-18-2026.md`.

**Do not sign out of the VS Code ChatGPT extension to free the lock** (tried
2026-10-22). Its codex process keeps running and keeps the lock, and the
sign-out deletes the shared `~/.codex/auth.json`, logging the harness CLI out
too. Stop the extension's codex process instead. If the CLI is already signed out,
`codex-run login --device-auth` in the harness tmux `codex` window gives a URL
and a 15-minute code for the user.

When stopping the holder, match on the resolved `/proc/<pid>/exe`, never on the
command string: `pgrep -f "codex app-server daemon"` matches the very shell
running the search and kills it mid-script (happened 2026-09-17).

Related: [[llm-serving-split-architecture]]
