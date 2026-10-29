---
name: harness-job-weekly-expiry
description: The persistent harness job hits its 6-day walltime weekly; what breaks, what changes on restart, and the order GPU jobs depend on
metadata:
  type: project
---

`~/vsc_setup/cpu_long.sh` runs with a **6-day walltime**, so the harness job
expires roughly weekly (`11267842` ended `TIMEOUT 6-00:00:20` on 2026-09-23).
When it does, DeepSeek, OpenCode, Tailscale and both remote controls all stop at
once, and `tmp/harness-endpoint.json` is left pointing at a dead job.

**Order matters.** Do not submit vLLM jobs before the harness is registered —
they fail preflight against the stale endpoint and waste the queue slot:

1. clear the stale `tmp/harness-endpoint.json` (verify the recorded job is not
   RUNNING first);
2. `sbatch ~/vsc_setup/cpu_long.sh`;
3. wait for it to RUN and write a fresh endpoint record;
4. then submit the vLLM jobs.

**What changes on every restart:** the DeepSeek launch token, the harness node's
sshd port, and the Claude and Codex remote-control identities (new environment
URL, new pairing code).

**What does not:** OpenCode's username and password, which live in
`opencode/private/credentials.json` rather than being generated per job, and the
Tailscale hostname `pitt-qwen-svs64.tail079ecc.ts.net` with its ports 8000/3080/4096.

Read the DeepSeek token on the node that writes it, not from a login node — NFS
attribute caching on `/vast` has repeatedly shown the log as empty and then as
missing before it appeared with content.

`PROJECT_DIR` in that script sets where the Claude/Codex remote-control windows
open: axlotl-kg -> revampp (2026-10-16) -> **train-igloo (2026-10-17, job
`11966348`)**. Edit it with a dated `.bak` before resubmitting.

Since 2026-10-18 the job is **4 CPU / 16 GB with the Sun Room demo off**; the
harness alone needs ~0.02 cores and ~3 GB. `~/vsc_setup/cpu_long_demo.sh`
(run directly, not sbatch) submits the same script at 16/64 with `LLM_DEMO=1`
for the demo or the orchestrator. The user prefers the light job by default.

Related: [[llm-serving-split-architecture]], [[codex-nfs-lock-holders]]
