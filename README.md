# Qwen3.8 Flash Next on Pitt CRC

For coding agents and session handoffs, see [PROJECT_GUIDE.md](PROJECT_GUIDE.md)
and [portable project memory](project_memory/MEMORY.md).

Working, validated 2026-09-14. Everything is under
`/vast/djishnu/sanjyot-vast/llm-serving`, independently of revampp.
The initial benchmark released its GPU allocations. Later serving sessions are
short-lived; check Slurm for current availability.

## Measured result

Qwen/Qwen3.8-Flash-Next-FP8 on **two RTX PRO 6000 Blackwell Server Edition 96GB GPUs**
on `gpu-n82`, tensor parallelism 2, N-gram embedding CPU offload, vLLM.

| Trial | Input tokens | Output tokens | Engine decode tokens/s | End-to-end output tokens/s | First visible token (s) |
|---|---:|---:|---:|---:|---:|
| 1 | 2,422 | 256 | 116.524 | 86.277 | 0.780 |
| 2 | 2,422 | 256 | 116.412 | 107.467 | 0.192 |
| 3 | 2,422 | 256 | 116.525 | 107.642 | 0.190 |
| Median | | | **116.524** | **107.467** | **0.192** |

- One request at a time, thinking disabled, no speculative decoding/MTP.
- Each request has a distinct prompt prefix; prefix caching is enabled but the
  measured requests do not share a reusable full prefix block.
- Engine decode rate is `(output_tokens - 1) / engine_decode_seconds`, using
  differences in vLLM's Prometheus counters with exactly one completed request.
- Independent client streaming measurements agree: median 116.548 tokens/s.
- End-to-end output rate includes prefill and streaming overhead, excluding
  server startup and post-request metric collection.
- This is a small short-context benchmark, not an agent-task or long-context study.
- Server context limit: 32,768; actual tested prompts: 2,422 tokens. Text only.
- Weights used 62.63 GiB per GPU. The embedding table stays in host RAM.
- Chat returned `local inference works`; tool parser produced `add(a=2,b=3)`.
  A full OpenCode/Codex coding session was not tested.
- Successful startup: 192 seconds; successful Slurm job: 207 seconds (3m27s).
- All attempts combined: **21 GPU-minutes**. All allocations were released.

Raw data: `logs/smoke-3933102.json`. Summary: `benchmark-results.json`.

## MTP speed comparison

A paired two-RTX6K FP8 test measured **208.08 decode tokens/s with MTP3 versus
116.60 without it (1.785×)**, with 67.77% draft acceptance. Five sequential
2,422-input/512-output non-thinking trials. See [full results and limitations](MTP_BENCHMARK.md).
Serving still defaults to MTP disabled.

## Start a short serving session

The optional serving script uses the validated server settings and a **ten-minute
hard job limit**, including startup. It has been syntax-checked; the benchmark
validated the same vLLM settings. No serving job was submitted automatically.

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch serve_rtx.sbatch
squeue -M gpu -u "$USER"
# Read logs/serve-JOB_ID.log to find the GPU node and wait for API startup.
# Release the allocation as soon as finished:
scancel -M gpu JOB_ID
```

Resources: two RTX6Ks on one node, 32 CPUs, 256 GiB host RAM, QOS short,
account djishnu. Model downloads are disabled during GPU serving.
The server uses loopback port 8000 and model ID `qwen38`.

If the client runs on your laptop, tunnel through the login node (assuming CRC
permits SSH to your allocated compute node):

```bash
ssh -N -J USER@htc.crc.pitt.edu -L 8000:127.0.0.1:8000 USER@GPU_NODE
```

From the client machine, `curl http://127.0.0.1:8000/v1/models` should list `qwen38`.
`opencode.example.json` provides the custom OpenAI-compatible provider configuration;
merge it into your chosen OpenCode config. No existing harness config was changed.
Tools execute wherever OpenCode runs; inference runs on the GPU node.
Codex's Responses API integration has not been validated in this setup.

The benchmark disabled thinking per request with
`"chat_template_kwargs": {"enable_thinking": false}`. The serving script preserves
the model's default thinking behavior; task latency may therefore differ from the
non-thinking benchmark. The API accepts the same per-request override.

## OpenCode in your browser

See [OPENCODE.md](OPENCODE.md) for the authenticated browser interface and
`serve_opencode_rtx.sbatch` launch instructions. The link is
http://pitt-qwen-svs64.tail079ecc.ts.net:4096 while a serving job is active.
Credentials are kept in `opencode/private/credentials.json`.

## Tailscale access

For private access from devices in your tailnet, see [TAILSCALE.md](TAILSCALE.md).
Authenticate and test connectivity on CPU first, then use
`serve_tailscale_rtx.sbatch` for the same ten-minute serving allocation.
The harness base URL is `http://TAILNET_HOSTNAME:8000/v1`, model `qwen38`.

## Reproduce the benchmark

```bash
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch benchmark_rtx.sbatch
```

This runs chat/tool validation followed by three streaming measurements and always
stops its server. It uses a 480-second startup guard, 570-second outer watchdog,
and ten-minute Slurm wall limit. No automatic resubmissions or requeue.
Run only one allocation at a time; inspect failures before retrying.

## Downloads and runtime

- Pinned model revision and 144 expected files: `model-manifest.json`.
- Complete checkpoint size: 185,563,783,577 bytes, about 172.8 GiB.
- Completion marker: `weights/VERIFIED.json`, after all file sizes match the
  manifest and HF transfer checks complete. Not an independent full-file hash audit.
- `download_weights.py`: four-worker, resumable CPU-only download using `.venv`.
  The download was moved into a detached task and has finished; `logs/download.pid`
  is a historical PID and must not be used to signal a process without checking identity.
- `download-requirements.txt`: exact downloader environment packages.
- Runtime: `containers/qwen38-rootfs`, an Apptainer sandbox used read-only by default.
  It was extracted from `vllm/vllm-openai:qwen38-flash-next`; optional SIF compression
  was stopped after preserving and CPU-validating the finished root filesystem.
- OCI digest and layers: `container-manifest.json`; validation: `container-verified.json`.
- vLLM `0.1.dev20073+g8e685d198`; PyTorch `2.13.0+cu130`, including sm_120.
- Model-specific recipe requires this dedicated runtime; generic PyPI instructions
  were not used. `pull_container.sh` rebuilds the sandbox and refuses an existing destination.
- `eager` safetensors loading is used for NFS; compiled caches live under `cache/`.

To resume an incomplete checkpoint (do not run concurrent downloaders):

```bash
.venv/bin/python -u download_weights.py > logs/download.log 2>&1
```

## Hardware decisions and attempt history

Three-way tensor parallelism is unsupported by this model implementation: its two
QSA KV heads require a compatible TP split; TP3 fails the divisibility check.
The initial N-gram implementation also does not support pipeline parallelism.
Two RTX6Ks with CPU embedding offload worked; H200 inference was not tested.

| Job | Outcome | GPU allocation time |
|---|---|---:|
| 3932809 | srun rejected inherited per-CPU memory conflicting with per-node memory; fixed by unsetting inherited CPU/GPU memory variables | 1 second × 2 GPUs |
| 3932833 | Weights/cache fit and initialization completed, but the initial seven-minute startup guard expired as the API started | 422 seconds × 2 GPUs |
| 3933102 | Chat, tool parsing, and all three streaming benchmarks passed; automatic shutdown | 207 seconds × 2 GPUs |

Dry-run queue estimates were pessimistic; actual jobs backfilled promptly. The
final setup uses eight maximum sequences, graph captures [1,2,4,8], and disables
image/video input for this text-only initial deployment.

## Sources

- https://recipes.vllm.ai/Qwen/Qwen3.8-Flash-Next
- https://huggingface.co/Qwen/Qwen3.8-Flash-Next-FP8
- https://docs.vllm.ai/en/latest/api/vllm/models/qwen4_exp/nvidia/qsa/
- https://crc.pitt.edu/overview-crc-services/computing-hardware
- https://opencode.ai/docs/providers/

## H200 benchmark

Completed on two H200s: **129.02 tok/s without MTP, 264.29 tok/s with MTP3**
(2.048×), with CPU embedding offload. All benchmark GPUs released.
See [full comparison and limitations](H200_MTP_BENCHMARK.md) and
[structured results](h200-mtp-benchmark-results.json).

## Both web harnesses

DeepSeek Harness is installed alongside OpenCode. When a session is requested,
`serve_harnesses_rtx.sbatch` starts both against one Qwen/vLLM allocation:
OpenCode on Tailscale port 4096, DeepSeek on 3080. Two RTX6Ks, ten-minute cap.
[DeepSeek setup, sign-in, citation policy and validation limits](DEEPSEEK.md).
No inference job was started for installation.
