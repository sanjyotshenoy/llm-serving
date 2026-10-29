---
name: pending-dsh-plugin-hub
description: User asked (2026-09-17) to install the DSH plugin hub next session; prerequisites and the restart cost are already known
metadata: 
  node_type: memory
  type: project
  originSessionId: 12bcba2f-73c8-43f0-8eda-691dd1695432
  modified: 2026-09-17T05:43:09.408Z
---

Install the DeepSeek Harness plugin hub when next working on
`/vast/djishnu/sanjyot-vast/llm-serving`:

```
dsh plugin --profile web add @czj-git/dsh-plugin-hub
```

Requested by the user on 2026-09-17; not yet done.

**Run it the same way the harness runs, not bare.** Use `deepseek_server.py`'s
`environment()` (private `DSH_HOME` at `deepseek/home`, isolated npm cache, API
key vars stripped), with `deepseek/install/tools/node_modules/.bin` prepended to
PATH so `pnpm` is found. Bare `dsh` will either fail or write to the wrong home.

**Prerequisite already solved:** DSH needs `pnpm` for profile plugins and the
cluster has none. It is installed at `deepseek/install/tools` (pnpm 12.4.2).
`corepack enable` does not work here because the Node install under `/software`
is read-only.

**Applying a plugin costs a restart of the whole harness stack.** Plugins load at
DSH startup, and `serve_with_tailscale.py` tears down every child when one exits,
so restarting DSH also cycles OpenCode and the Tailscale proxy. Restarting
regenerates the DeepSeek launch token, so hand the user the new one. Do it while
no GPU job is serving.

**Verify it actually loads before declaring success.** The previous plugin the
user asked for, `dsh-mobile-ui`, installed cleanly and then crashed DSH at
startup (its `package.json` says `"type": "module"` while `lib/index.js` uses
CommonJS `module.exports`, so Node 24 raises `ReferenceError: module is not
defined in ES module scope`), which took the entire harness stack down with it.
Check that ports 3080 and 4096 are listening after the restart, and that
`deepseek/logs/server-<jobid>.log` contains a token line rather than being empty.

Related: [[llm-serving-split-architecture]]
