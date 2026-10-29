#!/bin/bash
# Start the DeepSeek and OpenCode harnesses plus the Tailscale proxy on a CPU
# node, with no vLLM. A GPU job (serve_rtx_tunnel.sbatch) reverse-tunnels its
# vLLM to 127.0.0.1:8000 here, so the harness configuration needs no changes
# and vLLM itself stays loopback-bound on the GPU node.
#
# Intended to be run from the persistent tunnel job (~/vsc_setup/cpu_long.sh).
set -euo pipefail
ROOT=/vast/djishnu/sanjyot-vast/llm-serving
cd "$ROOT"
ENDPOINT="$ROOT/tmp/harness-endpoint.json"

fail() { echo "harness startup refused: $*" >&2; exit 1; }

# --- Failsafe 1: must run inside a Slurm allocation, so the node and lifetime
# are well defined and the endpoint record can be tied to a real job.
[[ -n "${SLURM_JOB_ID:-}" ]] || fail "no SLURM_JOB_ID; run this from the persistent CPU job."

# --- Failsafe 2: one instance only. The Tailscale identity, the OpenCode state
# directories and the DeepSeek home are all single-writer; a second copy on
# another node corrupts them (the same class of bug as the ~/.codex NFS lock).
if [[ -f "$ENDPOINT" ]]; then
  prev=$(python3 -c "import json;print(json.load(open('$ENDPOINT')).get('job_id',''))" 2>/dev/null || true)
  if [[ -n "$prev" && "$prev" != "${SLURM_JOB_ID}" ]]; then
    if squeue -M all -h -j "$prev" -o "%T" 2>/dev/null | grep -q RUNNING; then
      fail "job $prev is already running the harnesses. scancel it first, or remove $ENDPOINT if that is stale."
    fi
    echo "note: clearing stale endpoint record from finished job $prev."
  fi
fi

# --- Failsafe 3: required local state. Failing here is far cheaper than a
# half-started stack that appears healthy but cannot authenticate.
[[ -f "$ROOT/tailscale/private/node/tailscaled.state" ]] || fail "Tailscale not authenticated: ./tailscale_session.sh --mode login"
[[ -f "$ROOT/opencode/private/credentials.json" ]] || fail "missing opencode/private/credentials.json"
[[ -f "$ROOT/deepseek/home/settings.yaml" ]] || fail "missing deepseek/home/settings.yaml"
[[ -x "$ROOT/.venv/bin/python" ]] || fail "missing .venv/bin/python"

# --- Failsafe 4: never outlive the allocation. Derive the proxy lifetime from
# this job's real Slurm end time, minus a margin, exactly as the GPU scripts do.
margin=300
remaining=""
end=$(scontrol show job "$SLURM_JOB_ID" 2>/dev/null | grep -oP 'EndTime=\K\S+' | head -1 || true)
if [[ -n "$end" && "$end" != "Unknown" ]]; then
  end_epoch=$(date -d "$end" +%s 2>/dev/null || true)
  [[ -n "$end_epoch" ]] && remaining=$(( end_epoch - $(date +%s) - margin ))
fi
if [[ -z "$remaining" || "$remaining" -le 0 ]]; then
  echo "could not derive the Slurm end time; using 24h." >&2
  remaining=86400
fi

# Record where the GPU job should tunnel to. cpu_long.sh puts its sshd port in
# the job Comment; fall back to 22 if this job has no Comment.
ssh_port=$(scontrol show job "$SLURM_JOB_ID" 2>/dev/null | grep -oP 'Comment=\K\S+' | head -1 || true)
[[ "$ssh_port" =~ ^[0-9]+$ ]] || ssh_port=22
mkdir -p "$ROOT/tmp"
umask 077
python3 - "$ENDPOINT" "$SLURM_JOB_ID" "$(hostname -f)" "$ssh_port" "$remaining" "${SLURM_CLUSTER_NAME:-htc}" <<'PY'
import json, sys, time
path, job, node, port, secs, cluster = sys.argv[1:7]
json.dump({'job_id': job, 'cluster': cluster, 'node': node, 'ssh_port': int(port),
           'vllm_port': 8000, 'lifetime_seconds': int(secs),
           'started': time.strftime('%Y-%m-%dT%H:%M:%S%z')}, open(path, 'w'), indent=1)
PY
trap 'rm -f "$ENDPOINT"' EXIT

echo "Harnesses on $(hostname -f), sshd port ${ssh_port}, lifetime ${remaining}s."
echo "GPU side: env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch serve_rtx_tunnel.sbatch"

export LLM_VLLM=0
export LLM_OPENCODE=1
export LLM_DEEPSEEK=1
# Sun Room demo (port 7000) only when asked for: ~/vsc_setup/cpu_long_demo.sh.
export LLM_DEMO="${LLM_DEMO:-0}"
# Slack credentials for the Sun Room demo, if configured. Kept out of git.
if [[ "$LLM_DEMO" == 1 && -f "$ROOT/private/slack.env" ]]; then . "$ROOT/private/slack.env"; fi
export LLM_SESSION_DURATION="${remaining}s"
exec "$ROOT/.venv/bin/python" -u "$ROOT/serve_with_tailscale.py"
