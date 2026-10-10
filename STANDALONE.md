# Standalone sessions for other lab members

`standalone.sh` lets any member of the `djishnu` group serve Qwen3.8 from this
tree under their own Slurm user, without the persistent harness job and without
downloading weights. Collaborator instructions live in axlotl-kg's
`COLLABORATORS.md`. This file covers how the mode works.

## Design

- **Shared, read-only:** `weights/`, `containers/qwen38-rootfs`, `serve_rtx.sbatch`,
  `opencode/v1.18.30/opencode`, `opencode/opencode.json`. All are group-readable
  already (directories 2755, files 644/755). No permission change was needed.
- **Per user, private (`$LLM_STATE_DIR`, default `~/.llm-serving`, mode 700):**
  `logs/vllm-<jobid>.log`, `cache/` (vLLM/Triton/inductor/CUDA caches), the
  session claim and `endpoint.json` (mode 600).
- `serve_standalone.sbatch` takes the per-user claim, picks a free loopback port,
  writes `endpoint.json` (`mode: standalone`, `node`, `port`, `ready`), runs
  `serve_rtx.sbatch` with `QWEN_PORT` and `LLM_CACHE_DIR`, marks the record ready
  when `/v1/models` answers, and removes the record on exit. It cancels the same
  user's PENDING siblings (`race`), and stands down if that user already serves.
- vLLM binds 127.0.0.1 only. Clients use `ssh -L` to the GPU node over port 22.
  Verified 2026-10-09: TCP from htc-n48 to gpu-n33:22 connects, and SSH into an
  HTC node running your own job succeeds, with public-key authentication only.
  That the GPU cluster admits job owners the same way is assumed, not yet tested.
- `serve_rtx.sbatch` gained `LLM_CACHE_DIR`. Its default is unchanged
  (`$PWD/cache`), so the owner's tunnel/harness path behaves as before.

Nothing here touches `tmp/harness-endpoint.json`, `tmp/vllm-session.claim` or the
harness, so a collaborator's session can run alongside the owner's.

## Not covered

- GLM-5.3 (`glm53/`) still tunnels to the owner's harness only.
- Collaborators cannot use the OpenCode web UI, DeepSeek Harness or Tailscale
  path; those carry the owner's credentials and identities.

## Status

Implemented 2026-10-09. Syntax-checked; `sbatch --test-only` accepted on rtx6k
and h200. The axlotl-kg client path was tested against a stand-in server.
No real GPU session has run through `standalone.sh` yet.
