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

**Last updated:** 2026-10-28 (out-of-tree launchers, plan and memory copied into the repo)

Entries are grouped by topic, not chronology. Per-session narratives live in
`documentation/<MM-DD-YYYY>.md` and the Session History table at the end of this
guide; this section records only what is still true. **Treat anything about a
running job as historical until re-checked against Slurm.**

### What works

**Serving.** Qwen3.8-Flash-Next-FP8 on two RTX6Ks or two H200s, 262,144 context,
MTP optional. The split architecture (since 2026-09-17) keeps the harnesses in a
persistent CPU job while a GPU job runs only vLLM and reverse-tunnels it to
`127.0.0.1:8000` on the harness node.

**Three API protocols, all on the same port:**

| Protocol | Route | Status |
|---|---|---|
| OpenAI | `/v1/chat/completions` | validated; both harnesses use it |
| **Anthropic** | `/v1/messages` | **validated 2026-10-12** — Claude Code can drive the local model with no proxy; see "Launch and harness entry points" |
| Cohere | present in this build | never examined |

Codex Responses API compatibility remains untested.

**Harnesses.** OpenCode (port 4096, password in `opencode/private/`) and DeepSeek
Harness (port 3080, launch token regenerated per job). DSH additionally has
working Claude Pro/Max and ChatGPT subscription routes (both signed in and
validated with real requests, 2026-09-15). OpenCode's Anthropic route is
configured but **unauthenticated** — that build only accepts a raw API key, not
subscription OAuth, confirmed by testing all three sign-in surfaces.

**Sun Room demo (2026-10-12).** A live multi-agent demo for showing orchestration
to an audience, on **Tailscale port 7000**. Five agents with distinct
personalities hold a steerable group conversation on the local model; a director
picks who speaks, two can speak concurrently, agents can stay silent, and the
sidebar shows vLLM's own concurrency and throughput counters. It ends with an
agent posting to Slack — **gated behind an explicit confirmation**, since that
targets a real channel and pings a real person. Off by default since 2026-10-18; start it with
`~/vsc_setup/cpu_long_demo.sh` (which sets `LLM_DEMO=1`); the Tailscale proxy was rebuilt with a `--demo` flag to expose the
port. Credentials live in the git-ignored `private/slack.env`. The production
webhook is installed but **has never been fired**. See
[project_memory/sunroom_demo.md](project_memory/sunroom_demo.md).

**Standalone sessions (2026-10-09).** Other `djishnu` members can serve Qwen under
their own Slurm user from this tree's read-only weights via `standalone.sh` +
`serve_standalone.sbatch`, state in their own `~/.llm-serving`, independent of the
harness and its endpoint record. Dry-run/offline tested only; no real GPU session
yet. See [STANDALONE.md](STANDALONE.md).

**Multi-agent orchestrator (2026-10-16, design + pre-flight done, no code yet).**
A human-in-the-loop system to drive Opus/Qwen/GPT-6 agents against `revampp` in a
git worktree, watched in a browser on port 7000. Settled design, measured context
floors and the mandatory `--strict-mcp-config` finding are in
[project_memory/multiagent_orchestrator.md](project_memory/multiagent_orchestrator.md);
the execution plan is [project_memory/plans/multiagent_orchestrator_plan.md](project_memory/plans/multiagent_orchestrator_plan.md). **It reuses
the Sun Room's port, so the two cannot run at once.**

**Lab-meeting deck (2026-10-12).** A 17-slide 16:9 talk explaining LLM agents,
MCP and multi-agent orchestration, with the Sun Room as its worked example and a
schematic of how it runs. It lives **only as a Claude Artifact**, not in this
repository — <https://claude.ai/artifact/FnCQRa29X62KoQgukK1o1q> — and is private
until shared. Structure, the arguments it makes, the palette, and how to revise
it are in [project_memory/lab_meeting_deck.md](project_memory/lab_meeting_deck.md).

### Validated measurements

Two RTX6Ks, CPU embedding offload, concurrency 1, 2,422 input / 256 output tokens,
thinking off, text only (job `3933102`):

| Metric | Result |
|---|---:|
| Median engine decode rate | 116.524 tokens/s |
| Median client streaming decode rate | 116.548 tokens/s |
| Median end-to-end output rate | 107.467 tokens/s |
| Median time to first visible token | 0.192 seconds |
| Cold startup | 192 seconds |

**MTP speedups**, matched conditions, 512-output non-thinking trials:

| Hardware | Baseline | MTP3 | Gain |
|---|---:|---:|---|
| 2x RTX6K | 116.60 tok/s | 208.08 tok/s | 1.785x, 67.77% acceptance |
| 2x H200 | 129.02 tok/s | 264.29 tok/s | 2.048x |

Reports: [MTP](MTP_BENCHMARK.md), [H200](H200_MTP_BENCHMARK.md). Output hashes
differ between MTP and baseline; this does **not** establish deterministic
equality or coding quality. No benchmark here measures long-context behaviour —
all used 2,422-token prompts despite the 262,144 configured ceiling.

### Known broken or unverified

**GLM-5.3-Flash is downloaded and verified but has never served.** Both
2026-09-26/27 attempts died in KV cache setup: `--kv-cache-dtype fp8` is
incompatible with this model's MLA attention. The checkpoint is pure NoPE
(`qk_rope_head_dim = 0`), so the `fp8_ds_mla` kernel — which hardcodes
`pe_dim == 64` — can never apply. `glm53/serve.sbatch` now passes `fp8_e4m3`
(**untested**); if that fails too, drop `--kv-cache-dtype` for `bfloat16`. Target
4x H200 TP4 (+44.9 GiB headroom), not RTX6K: TP4 there leaves only +4.4 GiB, and
three of nine RTX6K nodes are down/draining. See documentation/10-12-2026.md.

**Never validated:** real coding-task quality on any model here, long-context
behaviour, DeepSeek-to-Qwen tool use in anger, and a full Claude Code session
against the Anthropic route (protocol proven, model behaviour not).

### Requested but not yet done

**DeepSeek plugin hub:** `dsh plugin --profile web add @czj-git/dsh-plugin-hub`
(asked 2026-09-17). Run it through `deepseek_server.py`'s `environment()` with
`deepseek/install/tools/node_modules/.bin` on PATH so `pnpm` is found, not as a
bare `dsh`. Applying a plugin restarts the whole harness stack and regenerates the
DeepSeek launch token, so do it while no GPU job is serving and hand the user the
new token. **Verify ports 3080 and 4096 afterwards:** the previously requested
`dsh-mobile-ui` plugin installed cleanly and then crashed DSH at startup, taking
OpenCode and the Tailscale proxy down with it.

**Next work when requested:** a full OpenCode session; Codex Responses
streaming/tools; realistic longer prompts or thinking workloads; alternate
hardware or MTP with bounded measurements.

### Operational reminders

- **The harness job expires weekly** (6-day walltime). On restart the DeepSeek
  token, the node's sshd port, and the Claude/Codex remote-control identities all
  change; OpenCode's password and the Tailscale hostname do not. Do not submit GPU
  jobs before the harness has re-registered its endpoint record.
- **Both tunnel scripts must pin `--clusters=htc`.** Left unpinned they have
  drifted to the smp cluster, where the QOS does not exist.
- Browser port is **4096**; older notes describing port 80 are historical.
- Tailscale: one shared identity may run at a time. Setup, credential handling
  and validation history are in [TAILSCALE.md](TAILSCALE.md) and
  [project_memory/tailscale_access.md](project_memory/tailscale_access.md).
- At the last verified handoff all GPU allocations were released. Recheck Slurm
  before relying on that in a later session.
- **Harness job `12035451`** on htc-1024-n0 (2026-10-25 01:45, 6-day limit),
  4 CPU / 16 GB, Sun Room demo **off**. The Claude and Codex remote controls open in
  **`revampp`** (`PROJECT_DIR` in `~/vsc_setup/cpu_long.sh`). Codex re-signed-in 2026-10-25
  after the 2026-10-22 VS Code sign-out; if signed out again, use `codex-run login
  --device-auth` in the tmux `codex` window. **Avoid htc-n90**: its NFS locking
  returns ENOLCK. See documentation/10-25-2026.md.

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
| `sunroom_server.py`, `sunroom_personas.py` | The Sun Room multi-agent demo (Tailscale port 7000) and all its content |
| `demo_server.py`, `demo_multiagent.py` | Earlier generic fan-out/fan-in demo: browser and terminal versions |
| `private/` | Secrets for the demo (Slack webhook, mention IDs) — git-ignored, mode 600 |
| `cluster/` | Copies of the `~/vsc_setup/` Slurm launchers (`cpu_long.sh` harness job, `cpu_long_demo.sh`, `cpu.sh`); the live copies are what Slurm runs |
| `project_memory/plans/`, `project_memory/claude_code_memory/` | Orchestrator execution plan and Claude Code's auto-memory notes, copied into the repo 2026-10-28 |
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
| 2026-09-16 | Context raised 32,768 to 262,144 after establishing the real ceiling is `max_position_embeddings`, not memory (hybrid attention, 24 KiB/token KV); MTP and configurable session length added to serving | [Session notes](documentation/09-16-2026.md) |
| 2026-09-17 | Split architecture: harnesses moved to the persistent CPU job, GPU jobs carry only vLLM and reverse-tunnel to it; first-to-start-wins race so jobs can be queued on several partitions safely | [Session notes](documentation/09-16-2026.md) |
| 2026-09-24 | Harness job found to expire weekly; remote controls repointed to axlotl-kg; Codex `~/.codex` lock traced to the VS Code ChatGPT extension rather than a duplicate tunnel job | [Session notes](documentation/09-16-2026.md) |
| 2026-09-26 | `LLM_TAKEOVER` added to preempt a running session onto better hardware, validated live; `cpu.sh` pinned to the htc cluster after jobs drifted to smp | [Session notes](documentation/09-16-2026.md) |
| 2026-10-04 | GLM-5.3-Flash serving tree moved into this project (327 GB, same filesystem, 5 ms); `cpu_long.sh` pinned to htc after its QOS was rejected on smp | [Session notes](documentation/10-12-2026.md) |
| 2026-10-09 | Standalone per-user Qwen sessions for other lab members from the shared read-only weights | [STANDALONE.md](STANDALONE.md) |
| 2026-10-12 | Built the Sun Room: a live, steerable five-agent demo on the local model with a director model for turn-taking, measured concurrency in the UI, and a confirmation-gated Slack post as its ending | [Sun Room](project_memory/sunroom_demo.md) |
| 2026-10-12 | Native Anthropic Messages API found and validated live (messages, tools, `tool_result` round-trip, streaming, streaming tool calls) so Claude Code can drive the local model with no proxy; GLM's never-served failure diagnosed to FP8 KV cache versus pure-NoPE MLA | [Session notes](documentation/10-12-2026.md) |
| 2026-10-16 | Lab-meeting deck on agents, MCP and multi-agent orchestration written up (it lives only as an Artifact, not in the repo); confirmed the harness job expired on schedule 2026-10-15 and recorded the restart order | [Session notes](documentation/10-16-2026.md) |
| 2026-10-16 | Multi-agent orchestrator designed and pre-flighted: revampp curated-committed and worktree-ready, harness resized to 16 CPU/64 GB and repointed at revampp, probes settled `CLAUDE_CONFIG_DIR` and a 310 s hook hold, and `--strict-mcp-config` found to cut a tool-using turn from 102k to 9.3k tokens (62x cost) | [Session notes](documentation/10-16-2026.md) |
| 2026-10-17 | Cancelled harness job `11957425` and resubmitted as `11966348` with the remote controls repointed revampp -> train-igloo; ports 3080/4096/7000 verified, endpoint record fresh | [Session notes](documentation/10-17-2026.md) |
| 2026-10-18 | Harness job cut from 16/64 to 4 CPU/16 GB after a node failure left it stuck pending (measured need ~0.02 cores, 2.7 GB); Sun Room demo now opt-in via a separate `cpu_long_demo.sh` | [Session notes](documentation/10-18-2026.md) |
| 2026-10-19 | Harness repointed to revampp-correlates (`11988619`); Codex blocked by the VS Code ChatGPT extension's lock | [Session notes](documentation/10-19-2026.md) |
| 2026-10-22 | Signing out of the VS Code extension found to keep its lock **and** delete the shared `~/.codex/auth.json`; Codex device-code sign-in left pending | [Session notes](documentation/10-22-2026.md) |
| 2026-10-25 | Harness moved to revampp (`12035451`, htc-1024-n0); first attempt on htc-n90 failed because that node's NFS locking returns ENOLCK | [Session notes](documentation/10-25-2026.md) |
| 2026-10-28 | Repo made self-contained for GitHub: `~/vsc_setup` launchers into `cluster/`, orchestrator plan and Claude Code memory into `project_memory/`; committed DeepSeek chat sessions untracked | [Session notes](documentation/10-28-2026.md) |
