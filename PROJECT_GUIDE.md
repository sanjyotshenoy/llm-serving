# Local LLM Project Guide

This is the shared guide for coding agents working in this standalone project.
`AGENTS.md` and `CLAUDE.md` are symlinks to this canonical file. Keep durable
knowledge here and in the shared memory/documentation directories so another
agent can resume without access to a previous conversation.

## Project boundary

**Root:** `/vast/djishnu/sanjyot-vast/llm-serving`

This project serves local open-weight LLMs on Pitt CRC for coding harnesses and
measures interactive inference performance. It is separate from the neighboring
`revampp` antibody project. Keep scripts, weights, runtime, logs, and project
notes here; do not read or modify revampp merely to work on this deployment.

## On session start

1. Read [portable project memory](project_memory/MEMORY.md) and relevant linked records.
2. Read today's file in `documentation/MM-DD-YYYY.md`, if present, and the most
   recent one or two dated notes.
3. Read this guide's Current Status and the relevant launch instructions in
   [README.md](README.md). Treat status records as historical until verified.
4. Inspect existing files before editing; preserve work from other sessions.
5. If this directory has its own `.git`, inspect its branch, recent log, and
   worktree state without modifying them. Do not run Git against an ancestor
   repository or initialize one merely to satisfy this step. No Git repository
   was created during initial setup.
6. Before GPU work, check the actual user queue and allocation settings. Reading
   docs or editing scripts does not require a GPU allocation.

## Resource policy and user preferences

The user explicitly requires careful GPU use and short jobs.

- Download weights and prepare containers without GPU allocations. Use a
  resumable background task or suitable CPU job for lengthy preparation.
- Complete local-file verification and relevant CPU checks before GPU submission.
- The validated starting allocation is **two RTX6K GPUs on one node**, 32 CPUs,
  256 GiB host RAM, account `djishnu`, QOS `short`, cluster `gpu`.
- Keep the default **ten-minute hard Slurm limit** unless the user authorizes a
  different limit. Do not silently increase GPU count, duration, or node count.
- Use one allocation at a time. End it as soon as the requested test finishes.
  Do not leave a serving job running after a benchmark.
- Investigate failure evidence before retrying. Do not add automatic retry or
  requeue loops. Verify that the preceding allocation has ended.
- Record submitted job IDs, outcomes, elapsed time, GPU count, and measurements.
  Sum top-level job allocation time rather than double-counting batch/extern steps.
- A queued job consumes no allocated GPU time, but its later execution must still
  be within the user's requested scope. Monitor authorized jobs through completion.
- Check a process's current identity before signaling it; historical PID files
  can refer to recycled PIDs. Cancel only jobs belonging to the current task.
- Existing user authorization carries across turns; routine authorized setup,
  fixes, and documentation do not require repeated confirmation.

## Pipeline

1. Pin the exact model revision and record all expected files in a manifest.
2. Download to shared storage using the isolated downloader environment.
3. Verify files and mark download completion.
4. Prepare the model-specific vLLM runtime with Apptainer.
5. Run offline inference in a bounded Slurm GPU allocation.
6. Validate chat/tool parsing and measure streaming decode and end-to-end rates.
7. Stop the server, verify GPU release, and save results and handoff notes.
8. Connect a coding harness through the local OpenAI-compatible endpoint when
   the user requests a serving session.

## Validated runtime and design decisions

- **Model:** `Qwen/Qwen3.8-Flash-Next-FP8`.
- **Revision:** `236dfdf285828023ca3bcd3f37366c58a3469b13`.
- **Weights:** 144 files, 185,563,783,577 bytes (approximately 172.8 GiB).
- **Container:** `containers/qwen38-rootfs`, an Apptainer sandbox extracted from
  `vllm/vllm-openai:qwen38-flash-next`; OCI digest is in `container-manifest.json`.
- **Runtime:** vLLM `0.1.dev20073+g8e685d198`, PyTorch `2.13.0+cu130`, CUDA 13.0;
  compiled GPU architectures include `sm_120`.
- `.venv` is the lightweight downloader/client environment. Inference runs inside
  the container; installing generic vLLM into `.venv` is not the validated setup.
- Use `module load apptainer/1.4.0` and `apptainer exec --nv` for GPU serving.
- **Two-way tensor parallelism**, Triton MoE backend, and **CPU N-gram embedding
  offload** (`VLLM_PLE_CPU_OFFLOAD=1`) are validated on RTX6K.
- TP3 is unsupported by this model implementation's two-KV-head divisibility
  rule. The initial implementation also does not support pipeline parallelism.
  Do not allocate three GPUs or multiple nodes assuming aggregate VRAM is enough.
- Use `eager` safetensors loading on this NFS filesystem.
- **Context ceiling is 262,144**, the checkpoint's `max_position_embeddings`.
  No `rope_scaling` ships with this checkpoint, so 1M context would require an
  untested 4x YaRN extrapolation; memory is not the limit. The model is hybrid
  attention (12 full-attention layers of 48, interval 4), so KV costs only
  24 KiB/token: 6 GiB at 256K, against ~53 GiB of KV budget on an H200 and
  ~15 GiB on an RTX6K. Benchmarks still run at 32,768 for comparability.
- Service is **text only**, **262,144 context** (raised from 32,768 on 2026-09-16;
  override with `QWEN_MAX_MODEL_LEN`), maximum eight sequences,
  graph capture sizes `[1,2,4,8]`, prefix caching enabled, MTP disabled.
- Tool parser: `qwen3_xml`; reasoning parser: `qwen3`.
- Keep model fetching offline inside GPU jobs. Save reusable caches under `cache/`.
- Model weights consume approximately **62.63 GiB per GPU** with this configuration.
  That number excludes KV cache and other runtime allocations.
- H200 TP2 execution is validated with CPU PLE offload. The no-offload attempt
  failed during compiler autotuning with CUDA OOM. See H200_MTP_BENCHMARK.md.

## Launch and harness entry points

Full operational instructions: [README.md](README.md).

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
# Launch only when a serving session is requested:
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch serve_rtx.sbatch
# Or reproduce the short validation/benchmark:
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch benchmark_rtx.sbatch
squeue -M gpu -u "$USER"
# Release the task's allocation when finished:
scancel -M gpu JOB_ID
```

These are entry points, not instructions to submit jobs merely upon reading this guide.
The scripts clear conflicting inherited memory variables before `srun` as well.

The serving endpoint is `http://127.0.0.1:8000/v1` on the allocated GPU node,
with model ID `qwen38`. Use an SSH tunnel or the optional [Tailscale setup](TAILSCALE.md) for a remote
client. vLLM stays loopback-bound; the Tailscale proxy exposes the API on its own
private network listener. Authenticate on CPU and stop that check before
launching `serve_tailscale_rtx.sbatch`; one shared identity may run at a time.

`opencode.example.json` is a configuration example, not an installed or tested
full coding-agent session. Tools run where the harness runs; inference runs on
the GPU node. Codex Responses API compatibility is still untested.

**This build also serves a native Anthropic Messages API**, so Claude Code can
drive the local model with no proxy or translation layer. `POST /v1/messages`
and `/v1/messages/count_tokens` are registered unconditionally by
`vllm/entrypoints/generate/api_router.py` — no flag required.

```bash
export ANTHROPIC_BASE_URL=http://pitt-qwen-svs64.tail079ecc.ts.net:8000
export ANTHROPIC_AUTH_TOKEN=local        # ignored by vLLM; the client requires one
export ANTHROPIC_MODEL=qwen38
claude
```

Verified live on 2026-10-12 against job 4354144: non-streaming messages, a tool
call returning a well-formed `tool_use` block, a `tool_result` round-trip
answered from the tool output, streaming text, and **streaming tool calls whose
`input_json_delta` fragments reassemble to valid JSON**. Two caveats: thinking is
always on through this route and counts against `max_tokens` (the
`chat_template_kwargs` trick from the OpenAI route is unavailable), and only the
protocol is proven — Claude Code's real system prompt and tool schemas are far
larger than those tests, so expect weaker multi-step behaviour from a model this
size, not wire-format failures. See documentation/10-12-2026.md.

## Benchmark interpretation

Report concurrency, actual prompt/output lengths, thinking settings, context
limit, hardware, offload, and warmup conditions alongside token rates.

- Engine decode rate: `(output_tokens - 1) / engine_decode_seconds`, excluding
  first-token latency. Read matching single-request vLLM metric deltas.
- Client streaming rate is an independent cross-check, not pure GPU kernel timing.
- End-to-end output rate includes prompt processing and streaming overhead.
- Do not substitute the periodic server throughput log for a single-request
  decode measurement; that log includes idle time and aggregation effects.
- The benchmark disables thinking per request. The normal serving script keeps
  the model's default thinking behavior, so task latency can differ.
- A 32K configured context does not mean a 32K prompt was benchmarked. The initial
  measurements used 2,422 input tokens and 256 generated tokens.
- Short generation benchmarks and parsed tool calls do not establish coding-task
  success, long-context quality, or complete harness compatibility.

## Known operational pitfalls

| Symptom | Finding and handling |
|---|---|
| `srun` rejects mutually exclusive memory options | Submission from a CPU Slurm allocation can inherit `SLURM_MEM_PER_CPU`; unset CPU/GPU memory variables when explicitly requesting per-node memory. |
| Startup stopped as API became ready | The initial 420-second guard was too short for cold initialization. Final guard is 480 seconds, outer watchdog 570 seconds, within the ten-minute Slurm limit. |
| Long SIF compression | The completed unpacked container works directly as an Apptainer sandbox. Preserve it before stopping a build that might clean its temporary directory. |
| CLI `--help` fails without GPUs | This runtime attempts device discovery during CLI construction. CPU imports, source checks, and GPU execution provide separate validation. |
| Far-future dry-run start estimate | Actual short jobs backfilled promptly during setup. Treat estimates as estimates, not guaranteed start times. |
| Model loads but no performance number exists | Keep status as unmeasured until actual timed generation completes; weight fit alone is not inference validation. |

## Current Status

**Standalone sessions for lab members (2026-10-09):** at the user's request,
other `djishnu` group members can serve Qwen3.8 under their own Slurm user from
this tree's read-only weights/container: `standalone.sh` +
`serve_standalone.sbatch`, state in their own `~/.llm-serving`. Independent of
the harness, its claim and its endpoint record. `serve_rtx.sbatch` gained an
optional `LLM_CACHE_DIR` (default unchanged). No permission changes were needed.
This repository itself is not shared with them. Dry-run/offline tested only;
no real GPU session yet. See [STANDALONE.md](STANDALONE.md) and
documentation/10-09-2026.md.

**Last updated:** 2026-09-15

**Claude route added to both harnesses (2026-09-15). DSH is signed in and
validated live; OpenCode is configured but only takes a raw API key.**
`anthropic: {}` is active in DSH's `deepseek/home/settings.yaml` (same
pattern as `openai-codex`) and `"anthropic"` is in OpenCode's
`enabled_providers`. `deepseek/import_pi_auth.mjs` now takes a provider
argument so it can import either grant. Both harnesses' existing CPU-only
preflight checks pass with the new routes present.

DSH sign-in completed the same cluster CLI flow used for ChatGPT
(`pi-ai login anthropic`, PKCE via `claude.ai/oauth/authorize` with a
manual-paste redirect since the browser is on another machine, then
`import_pi_auth.mjs anthropic`). The grant is stored at
`llm-pi-ai/anthropic` in DSH's private credential store, mode 600. A real
headless DSH request through the `anthropic` route
(`claude-haiku-4-5`, disposable test `DSH_HOME` pointed at the same
credential store, durable `settings.yaml` untouched) returned the exact
requested text — this Claude Pro/Max subscription route works. Local Qwen
stays the default model.

OpenCode's own subscription OAuth turned out not to be reachable: despite
the installed 1.18.30 binary's bundled UI string
`provider.connect.title.anthropicProMax` = "Sign in with Claude Pro/Max",
live-testing all three ways to reach it (`auth login -p anthropic`, `auth
login` with interactive provider selection, and the TUI's own "Connect a
provider" dialog) only ever offers **"Anthropic (API key)"** — no OAuth
option appears anywhere in this build. OpenCode's Anthropic route needs a
real `ANTHROPIC_API_KEY`-style key (separate from the Claude Pro/Max
credential DSH now uses) before it will work; none was supplied, so
OpenCode's Claude route is configured but not yet signed in. See
[DeepSeek guide](DEEPSEEK.md) and [OpenCode guide](OPENCODE.md).

**DeepSeek Harness installed (2026-09-15):** `0.1.5-rc.1`, local Qwen route,
persistent evidence/citation policy, CPU web/auth and mock-model checks passed.
`serve_harnesses_rtx.sbatch` starts both OpenCode (4096) and DeepSeek (3080)
against one vLLM server, with two RTX6Ks and a ten-minute limit. No GPU job
submitted for installation. Real DeepSeek-to-Qwen tool use remains untested.
See [DeepSeek guide](DEEPSEEK.md).

**ChatGPT subscription route added (2026-09-15):** the DSH pi-ai adapter's
`openai-codex` route is activated and its catalog includes GPT-6 Astra. Because
the current Models page cannot initiate OAuth, use the headless device-code flow
and `deepseek/import_pi_auth.mjs`; the resulting grant belongs in the private
DSH credential store. Login and a real DSH GPT-6 Astra request passed using the
ChatGPT subscription; Astra requires reasoning `low` or higher in this adapter.
Local Qwen remains the default. No GPU allocation was used.

**H200 comparison complete:** two H200s, CPU embedding offload, baseline
129.02 / MTP3 264.29 decode tokens/s (2.048×). Jobs 3945533/3945534 COMPLETED;
all allocations released. Including the failed initial no-offload attempt,
45.27 GPU-minutes used. See [H200 report](H200_MTP_BENCHMARK.md).

**Current browser port:** reverted to **4096** at user request. Use
`http://pitt-qwen-svs64.tail079ecc.ts.net:4096` on the next serving launch.
Historical port-80 session notes below describe earlier runs.

**Latest requested test session:** job `3944057` on gpu-n80, two RTX6Ks,
started 12:56:17 Eastern on 2026-09-14. OpenCode-to-Qwen check passed at
13:00:41. Browser URL: `http://pitt-qwen-svs64.tail079ecc.ts.net:4096`.
Automatic stop around 13:06 Eastern; check Slurm for current availability.
Evidence: `logs/opencode-3944057-validation.json`.

**Inference and benchmark validated.** Job `3933102` completed on two RTX6Ks on
`gpu-n82`. Chat returned `local inference works`, tool parsing produced
`add(a=2,b=3)`, and all three streaming trials passed.

| Metric | Validated result |
|---|---:|
| Median engine decode rate | 116.524 tokens/s |
| Median client streaming decode rate | 116.548 tokens/s |
| Median end-to-end output rate | 107.467 tokens/s |
| Median time to first visible token | 0.192 seconds |
| Successful startup | 192 seconds |
| Successful job duration | 207 seconds |
| GPU time across all initial attempts | 21 GPU-minutes |

Settings: concurrency 1, three trials, 2,422 input / 256 output tokens, thinking off,
text only, no MTP, two-GPU TP with CPU embedding offload.

**At the last verified handoff, all GPU allocations were released.** Recheck Slurm
before relying on that statement in a later session. All weights and the runtime
are local. Serving and benchmark scripts are available; no persistent server was
left running. This guide's creation required no GPU job.

**Tailscale setup added:** official 1.102.4 tsnet proxy, private persistent login,
CPU-only health-check mode, and a bounded Slurm wrapper. Browser authentication
is confirmed after correcting the account, and the user confirmed a laptop
health check. Requested serving job `3943685` started on `gpu-n77` around
12:13 Eastern on 2026-09-14, with two RTX6Ks and a ten-minute hard limit.
Tailscale reconnected and a local chat request passed at 12:17:07 Eastern.
The user can access model `qwen38` at
`http://pitt-qwen-svs64.tail079ecc.ts.net:8000/v1` until the proxy/job ends around
12:23 Eastern. Recheck Slurm before assuming this short-lived session is still
available. Validation evidence: `logs/serve-tailnet-3943685-validation.json`.
See [Tailscale handoff](project_memory/tailscale_access.md).

**GLM-5.3-Flash is downloaded and verified but has never served.** Both 2026-09-26/27
attempts died in KV cache setup: `--kv-cache-dtype fp8` is incompatible with this
model's MLA attention. The checkpoint is pure NoPE (`qk_rope_head_dim = 0`), so
the `fp8_ds_mla` kernel — which hardcodes `pe_dim == 64` — can never apply to it.
`glm53/serve.sbatch` now passes `fp8_e4m3` (untested); if that fails too, drop
`--kv-cache-dtype` for `bfloat16`. Target 4x H200 TP4 (+44.9 GiB headroom), not
RTX6K: TP4 there leaves only +4.4 GiB, and three of nine RTX6K nodes are
down/draining. See documentation/10-12-2026.md.

**Requested but not yet done:** install the DeepSeek plugin hub,
`dsh plugin --profile web add @czj-git/dsh-plugin-hub` (asked 2026-09-17).
Run it through `deepseek_server.py`'s `environment()` with
`deepseek/install/tools/node_modules/.bin` on PATH so `pnpm` is found, not as
a bare `dsh`. Applying a plugin needs a restart of the whole harness stack,
which regenerates the DeepSeek launch token, so do it while no GPU job is
serving and hand the user the new token. Verify ports 3080 and 4096 are
listening afterwards: the previously requested `dsh-mobile-ui` plugin
installed fine and then crashed DSH at startup, taking OpenCode and the
Tailscale proxy down with it.

**Next work when requested:** run a full OpenCode session; separately validate
Codex Responses streaming/tools; measure realistic longer prompts or thinking
workloads; evaluate alternate hardware or MTP with bounded measurements.

**OpenCode browser added:** [OPENCODE.md](OPENCODE.md) documents the password-
protected Tailscale UI on port 80. Requested job `3943813` started on gpu-n77
at 12:26:45 Eastern on 2026-09-14 with the same ten-minute limit. CPU auth/UI/
provider checks passed; the authenticated OpenCode-to-Qwen message check
passed at 12:29:24 Eastern, returning "OpenCode is ready.". The session
automatically stops around 12:36 Eastern; recheck current job state.
Passwords are stored only under `opencode/private/` and must not enter docs.

**MTP comparison complete (2026-09-14):** same-node MTP3 decode 208.08 versus
116.60 tokens/s baseline (**1.785×**), 67.77% draft acceptance, five sequential
2,422-input/512-output non-thinking trials. Jobs 3944551/3944602 completed and
released, 18.53 GPU-minutes total. Output hashes differed; this does not validate
deterministic equality or coding quality. Serving defaults remain MTP-off.
See [full MTP report](MTP_BENCHMARK.md).

## Key Files

| File | Purpose |
|---|---|
| `DEEPSEEK.md`, `deepseek_server.py`, `serve_harnesses_rtx.sbatch` | DeepSeek setup and combined harness launch |
| `deepseek/import_pi_auth.mjs` | Import a pi-ai OAuth grant (`openai-codex` default, or `anthropic`) into DSH without printing it |
| `deepseek/home/AGENTS.md`, `deepseek/home/settings.yaml` | Personal evidence policy and local Qwen settings |
| `PROJECT_GUIDE.md` | Canonical shared project/agent guide |
| `standalone.sh`, `serve_standalone.sbatch`, `STANDALONE.md` | Per-user Qwen sessions for other lab members from the shared weights |
| `AGENTS.md`, `CLAUDE.md` | Symlinks to the canonical guide |
| `README.md` | User-facing launch, tunnel, and benchmark instructions |
| `project_memory/MEMORY.md` | Portable handoff index |
| `documentation/<MM-DD-YYYY>.md` | Dated implementation and session notes |
| `OPENCODE.md`, `opencode_server.py`, `serve_opencode_rtx.sbatch` | Authenticated browser interface and combined serving launch |
| `opencode/opencode.json`, `opencode/preflight.py` | Local-only provider configuration and CPU checks |
| `TAILSCALE.md`, `tailscale_session.sh` | Private networking setup, login, and CPU checks |
| `serve_tailscale_rtx.sbatch`, `serve_with_tailscale.py` | Tailscale plus vLLM lifecycle in the same short allocation |
| `tailscale/proxy/`, `tailscale/build_proxy.sh` | Pinned tsnet source, streaming tests, and rebuild command |
| `serve_rtx.sbatch` | Ten-minute serving allocation using validated settings |
| `benchmark_mtp_h200.sbatch`, `h200-benchmark-submission.json` | Validated H200 baseline/MTP3 pair; submission history |
| `benchmark_mtp_rtx.sbatch`, `compare_mtp.py` | Bounded MTP/baseline measurements and matching-run comparison |
| `MTP_BENCHMARK.md`, `mtp-benchmark-results.json` | MTP speedup, acceptance, resource use and limitations |
| `benchmark_rtx.sbatch` | Two-RTX6K validation and benchmark allocation |
| `smoke.sbatch` | Original H200 template; not GPU-validated on H200 |
| `smoke_check.py` | Server lifecycle, readiness, chat/tool checks, benchmark, cleanup |
| `benchmark_client.py` | Streaming measurement plus engine metric cross-check |
| `benchmark-results.json` | Benchmark summary and resource accounting |
| `logs/smoke-3933102.json` | Raw successful validation and measurements |
| `model-manifest.json`, `weights/VERIFIED.json` | Pinned checkpoint and completion record |
| `download_weights.py`, `download-requirements.txt` | Resumable downloader and environment versions |
| `container-manifest.json`, `container-verified.json` | Runtime provenance and validation |
| `containers/qwen38-rootfs`, `pull_container.sh` | Executable runtime and reconstruction entry point |
| `opencode.example.json` | Optional OpenCode provider configuration |
| `glm53/` | GLM-5.3-Flash serving tree: weights and container are git-ignored; has never served successfully |
| `logs/`, `cache/`, `tmp/`, `weights/` | Outputs, reusable caches, scratch, and checkpoint data |

## Cross-agent continuity

At the end of meaningful work:

1. Update focused records in `project_memory/` and their index when needed.
2. Add implementation details, evidence, limitations, and handoff state to the
   day's documentation file.
3. Update this guide's Current Status, Session History, and affected Key Files.
4. Keep README launch instructions consistent with the actual scripts.
5. Preserve raw measurements and identify which model/runtime revisions produced them.

If Git is introduced later, include the relevant guide, memory, and documentation
updates with code changes before committing. Do not put weights, containers,
environments, or generated caches into Git. This documentation workflow does not
itself authorize creating a repository, publishing changes, or spending GPU time.

## Session History

| Date | Summary | Notes |
|---|---|---|
| 2026-09-14 | Standalone deployment created; downloads and CPU runtime validation complete; two RTX6Ks with embedding offload achieve 116.5 decode tokens/s; all GPUs released; launch/harness examples and portable agent guide added | [Session notes](documentation/09-14-2026.md) |
| 2026-09-14 | Added Tailscale single-port proxy and CPU sign-in/check flow; bounded Slurm integration; no GPU submission | [Tailscale instructions](TAILSCALE.md) |
| 2026-09-14 | Laptop Tailscale check confirmed; requested two-RTX6K serving job 3943685 launched with ten-minute limit | [Session notes](documentation/09-14-2026.md) |
| 2026-09-14 | Installed authenticated OpenCode browser UI, passed CPU checks, and launched requested combined job 3943813 | [OpenCode instructions](OPENCODE.md) |
| 2026-09-14 | Requested port-80 test session 3943957 started; authenticated OpenCode-to-Qwen check passed | [Session notes](documentation/09-14-2026.md) |
| 2026-09-14 | Requested port-4096 session 3944057 started; OpenCode-to-Qwen validation passed | [Session notes](documentation/09-14-2026.md) |
| 2026-09-14 | Paired RTX6K FP8 MTP3 benchmark: 1.785× decode speedup, 67.77% acceptance, 18.53 GPU-minutes; allocations released | [MTP report](MTP_BENCHMARK.md) |

| 2026-09-14 | Requested H200 pair queued: 3945322 baseline then 3945341 MTP3, two GPUs/10 minutes each, no results yet | [H200 handoff](project_memory/h200_benchmark.md) |

| 2026-09-14 | H200 pair completed: 129.02 / 264.29 tok/s, 2.048× MTP gain; all GPUs released | [H200 report](H200_MTP_BENCHMARK.md) |

| 2026-09-15 | DeepSeek Harness added alongside OpenCode; persistent citation policy; CPU auth/proxy/mock-adapter checks passed; no GPU jobs | [DeepSeek guide](DEEPSEEK.md) |
| 2026-09-15 | Activated DSH's ChatGPT/Codex OAuth route and added a private headless-login import path; GPT-6 Astra appears in the installed catalog | [Session notes](documentation/09-15-2026.md) |
| 2026-09-15 | Added Claude/Anthropic as a selectable provider in both harnesses (DSH `anthropic` pi-ai route, OpenCode `enabled_providers`); generalized the OAuth-grant importer; CPU preflight passed on both; sign-in left for the user, no live Claude request yet | [Session notes](documentation/09-15-2026.md) |
| 2026-09-15 | Completed DSH's Claude Pro/Max sign-in live (browser step done together with the user) and validated a real headless request; attempted OpenCode's equivalent sign-in three ways and found this build only offers API-key entry for Anthropic, not the OAuth its bundled UI strings suggest — corrected the docs | [Session notes](documentation/09-15-2026.md) |
