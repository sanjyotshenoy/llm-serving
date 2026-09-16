# OpenCode browser interface

The authenticated OpenCode interface is served through your existing Tailscale
node at **http://pitt-qwen-svs64.tail079ecc.ts.net:4096** while an OpenCode serving
job is active. Connect your laptop to the same tailnet first.

Username: **opencode**. The generated password is stored in the owner-only file
`opencode/private/credentials.json`; it is not copied into these documents.
Tailscale exposes port 4096 and forwards it to OpenCode on localhost:4096. The browser prompts for HTTP Basic authentication. Traffic between tailnet
peers is encrypted by Tailscale. Both OpenCode and the Tailscale web proxy
require credentials; no public Funnel or cluster-wide listener is configured.

## Launch a short session

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch serve_opencode_rtx.sbatch
squeue -M gpu -u "$USER"
# Read logs/serve-opencode-JOB_ID.log for startup.
# Stop when finished:
scancel -M gpu JOB_ID
```

The allocation uses two RTX6Ks, 32 CPUs, 256 GiB RAM and the existing ten-minute
hard limit, including model startup. The Tailscale proxy stops after 570 seconds
and the supervisor releases the job. OpenCode and its terminal/tool processes
run on the allocated GPU node in `/vast/djishnu/sanjyot-vast/llm-serving`.
The selected model is **HTC Qwen3.8 / Qwen3.8 Flash Next FP8**, ID
`htc-qwen/qwen38`. A browser page becoming ready does not mean the model has
finished loading; wait for vLLM readiness before sending prompts.

The browser and model go offline when the job ends. Session data and credentials
remain on shared storage under `opencode/`, so the same link and password can
be used for the next requested session. Run only one session with this Tailscale
identity at once. Stop any CPU Tailscale check before submitting this job.

## Installed configuration

- OpenCode **1.18.30**, official Linux x64 baseline release; downloaded archive
  verified against GitHub release SHA256. See `opencode/install-manifest.json`.
- `opencode_server.py` loads credentials, isolates XDG configuration/data/cache/
  state under `opencode/`, and launches the loopback web server on port 4096.
- `opencode/opencode.json` enables the local `htc-qwen` provider by default; no
  cloud model credentials are needed for it. Automatic updates, sharing and
  snapshots are disabled. `--pure` disables external plugins.
- `anthropic` was added to `enabled_providers` (2026-09-15) so Claude is
  selectable alongside local Qwen; no custom `provider` block is needed the
  way `htc-qwen` has one.
- **Correction (2026-09-15, superseding the note originally written here):**
  the installed binary's bundled UI strings include
  `provider.connect.title.anthropicProMax` = "Sign in with Claude Pro/Max",
  which looked like native subscription OAuth support. Live-tested it three
  ways in this exact 1.18.30 build — `opencode auth login -p anthropic`,
  the same command with interactive provider selection, and the TUI's own
  "Connect a provider" dialog (`ctrl+x m` → `ctrl+a`) — and all three only
  ever offer **"Anthropic (API key)"**; no Claude Pro/Max OAuth option
  appears anywhere, and searching the connect-provider list for "claude"
  returns no results. The bundled string is not wired to a reachable flow in
  this build. Treat OpenCode's Anthropic support here as **API-key only**
  until a newer build is verified otherwise.
- To actually connect Claude in OpenCode today, supply a real
  `ANTHROPIC_API_KEY`-style key at the "Enter your API key" prompt — from an
  interactive terminal (`./opencode/v1.18.30/opencode auth login -p
  anthropic`, with the same isolated `XDG_*`/`OPENCODE_CONFIG` env as
  `opencode_server.py`) or the TUI's connect-provider dialog. This is a
  standard Anthropic Console API key (separate billing from a Claude Pro/Max
  subscription), not the same credential DSH's `anthropic` OAuth route uses.
  Not yet signed in: `opencode models`/`/config/providers` only list an
  authenticated provider, so `anthropic` will not appear there until a key is
  added.
- Model base URL is `http://127.0.0.1:8000/v1` because OpenCode and vLLM run on the
  same allocated node. The separate Tailscale model API remains on port 8000.
- The optional tsnet web listener forwards Tailscale port 4096 to local port 4096 only when the supervisor
  enables it with the private credentials file. Unknown ports remain rejected.
- Heavy model/container/cache directories are excluded from file watching.
- `opencode/private/`, session data, caches and downloaded binaries are excluded
  from future Git tracking. Do not commit or share the credentials/state files.

## Checks

CPU preflight, without GPU allocation:

```bash
.venv/bin/python -u opencode/preflight.py
```

This starts a temporary loopback server, checks unauthenticated rejection,
authenticated health/config/provider endpoints and browser HTML, then stops it.
Do not run it on a host where another OpenCode session already occupies 4096.
Go proxy tests also check missing/wrong passwords, restricted model API paths,
and immediate SSE token flushing: `bash tailscale/build_proxy.sh`.

`opencode/verify_session.py` performs one small authenticated OpenCode-to-Qwen
prompt check inside an existing allocation. It creates a session named
"Qwen connection check" and requests no tool use. This is a connectivity check,
not a benchmark or a demonstration of coding-task quality.

Sources: [OpenCode Web](https://opencode.ai/docs/web/),
[OpenCode server authentication](https://opencode.ai/docs/server/),
[OpenCode configuration](https://opencode.ai/docs/config/).
