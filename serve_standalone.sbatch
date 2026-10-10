#!/bin/bash
#SBATCH --job-name=qwen38-standalone
#SBATCH --clusters=gpu
#SBATCH --partition=rtx6k
#SBATCH --account=djishnu
#SBATCH --qos=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=04:00:00
#SBATCH --no-requeue
#
# Qwen3.8 for any member of the djishnu group, under their own Slurm account,
# with no dependence on the owner's persistent harness job.
#
# The weights, container and serving script in this tree are read-only to
# other users. Everything this job writes (logs, compile caches, the endpoint
# record) goes to the submitter's own state directory, by default
# ~/.llm-serving. vLLM listens on 127.0.0.1 only; clients reach it with an SSH
# tunnel to this node, which Slurm permits while the job is running.
#
# Submit through standalone.sh, which creates the state and log directories:
#   /vast/djishnu/sanjyot-vast/llm-serving/standalone.sh start
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
# sbatch runs a spooled copy of this file, so the tree cannot be found from $0.
ROOT="${LLM_SERVING_ROOT:-/vast/djishnu/sanjyot-vast/llm-serving}"
STATE="${LLM_STATE_DIR:-$HOME/.llm-serving}"
RECORD="$STATE/endpoint.json"
CLAIM="$STATE/session.claim"
NAME=qwen38-standalone

fail() { echo "ERROR: $*" >&2; exit 1; }
cd "$ROOT"
mkdir -p "$STATE/cache"
chmod 700 "$STATE"

# --- One session per user. The record names a single job, so a second serving
# job would silently redirect clients. mkdir is atomic, so two jobs starting in
# the same instant cannot both claim.
if ! mkdir "$CLAIM" 2>/dev/null; then
  holder=$(cat "$CLAIM/job" 2>/dev/null || true)
  if [[ -n "$holder" ]] && squeue -M gpu -h -j "$holder" -o "%T" 2>/dev/null | grep -q RUNNING; then
    echo "Standing down: your job $holder is already serving (see $RECORD)."
    exit 0
  fi
  echo "note: clearing a stale claim from job ${holder:-unknown}."
  rm -rf "$CLAIM"
  mkdir "$CLAIM" 2>/dev/null || { echo "Standing down: could not take the session claim."; exit 0; }
fi
echo "$SLURM_JOB_ID" > "$CLAIM/job"

# Won: cancel this user's still-queued siblings (standalone.sh race queues one
# per partition). Only PENDING jobs of this name and user.
if [[ "${LLM_RACE:-1}" == "1" ]]; then
  for sib in $(squeue -M gpu -h -u "$USER" -n "$NAME" -t PENDING -o "%i" 2>/dev/null | grep -vx "$SLURM_JOB_ID" || true); do
    echo "Cancelling queued sibling job $sib (this session won the race)."
    scancel -M gpu "$sib" || true
  done
fi

# --- GPU nodes are shared, so take whatever loopback port is free.
PORT=$(python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()")
[[ -n "$PORT" ]] || fail "could not find a free local port."
NODE=$(hostname -f 2>/dev/null || hostname)

write_record() {
  python3 - "$RECORD" "$1" "$SLURM_JOB_ID" "$NODE" "$PORT" "$USER" <<'PY'
import json, os, sys, time
path, ready, job, node, port, user = sys.argv[1:7]
rec = {"mode": "standalone", "model": "qwen38", "cluster": "gpu",
       "job_id": job, "node": node, "port": int(port), "user": user,
       "ready": ready == "1",
       "updated": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
tmp = f"{path}.{job}.tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(rec, f, indent=1)
os.replace(tmp, path)
PY
}

cleanup() {
  echo "Stopping vLLM and releasing the session."
  [[ -n "${VLLM_PID:-}" ]] && kill "$VLLM_PID" 2>/dev/null || true
  # Remove the record only if it is still ours.
  if grep -q "\"job_id\": \"$SLURM_JOB_ID\"" "$RECORD" 2>/dev/null; then rm -f "$RECORD"; fi
  rm -rf "$CLAIM"
}
trap cleanup EXIT INT TERM HUP

write_record 0
echo "Serving qwen38 on $NODE:127.0.0.1:$PORT for $USER (record: $RECORD)."

export QWEN_PORT="$PORT"
export LLM_CACHE_DIR="$STATE/cache"
export QWEN_MTP_TOKENS="${QWEN_MTP_TOKENS:-3}"
# Background + wait, so a Slurm TERM at the time limit runs the cleanup trap.
bash "$ROOT/serve_rtx.sbatch" &
VLLM_PID=$!

# Mark the record ready once the model answers (weights take ~5 minutes).
for _ in $(seq 1 180); do
  kill -0 "$VLLM_PID" 2>/dev/null || break
  if curl -sf -m 5 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then
    write_record 1
    echo "Model ready at $(date)."
    break
  fi
  sleep 10
done
wait "$VLLM_PID"
