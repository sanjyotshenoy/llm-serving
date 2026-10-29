---
name: llm-serving-split-architecture
description: Harnesses run persistently on a CPU node; GPU jobs carry only vLLM and reach them by SSH reverse tunnel. Two cluster traps to avoid.
metadata: 
  node_type: memory
  type: project
  originSessionId: 12bcba2f-73c8-43f0-8eda-691dd1695432
  modified: 2026-09-17T05:43:27.572Z
---

Since 2026-09-17, `/vast/djishnu/sanjyot-vast/llm-serving` is split in two:

- **Persistent CPU job** (`~/vsc_setup/cpu_long.sh`, `htc-htc-l`, 6 days) runs
  Claude remote control, Codex remote control, DeepSeek, OpenCode, the Tailscale
  proxy and sshd. Started by `start_harnesses_cpu.sh`, which uses
  `LLM_VLLM=0` in `serve_with_tailscale.py`. Only one may run at a time.
- **GPU job** (`serve_rtx_tunnel.sbatch`) runs *only* vLLM, and opens
  `ssh -N -R 8000:127.0.0.1:$QWEN_PORT` back to the harness node.

The harnesses keep pointing at `127.0.0.1:8000` and never need reconfiguring,
and vLLM stays loopback-bound rather than exposed to the cluster network. URLs
and the DeepSeek launch token are now stable across GPU sessions.

**Why:** the harnesses are CPU-only HTTP clients. Keeping them in the GPU job
wasted GPU time and churned their URLs and token on every allocation.

Two cluster traps, both found the hard way:

1. **Cross-cluster `squeue` is unreliable from a compute node.** The GPU job runs
   on `gpu`, the harness job on `htc`. Both a bare `squeue -j` and `squeue -M all`
   return nothing on stdout from a GPU node even for a healthy job. Never gate on
   it — the SSH check is authoritative, since the harness job's sshd dies with
   the job.
2. **GPU compute nodes are shared, so port 8000 there may belong to someone
   else.** vLLM failed with `Address already in use` on `gpu-n90`. The GPU side
   now picks a free local port and tunnels `remote 8000 -> local $QWEN_PORT`;
   `serve_rtx.sbatch` takes `QWEN_PORT` with a default of 8000.

Put cheap preflights before the 172 GiB weight load — a mistake then costs
seconds instead of six minutes.

Related: [[pending-dsh-plugin-hub]]
