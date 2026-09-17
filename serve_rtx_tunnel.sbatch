#!/bin/bash
#SBATCH --job-name=qwen38-vllm-tunnel
#SBATCH --clusters=gpu
#SBATCH --partition=rtx6k
#SBATCH --account=djishnu
#SBATCH --qos=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=01:00:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/logs/vllm-tunnel-%j.log
#
# vLLM only. The harnesses and the Tailscale proxy live in the persistent CPU
# job; this job reverse-tunnels its loopback vLLM port to that node so their
# 127.0.0.1:8000 configuration keeps working and vLLM is never exposed to the
# cluster network.
#
#   sbatch serve_rtx_tunnel.sbatch                     # 1 hour, this partition
#   sbatch --time=04:00:00 serve_rtx_tunnel.sbatch     # longer
#   sbatch --partition=h200 serve_rtx_tunnel.sbatch    # H200 instead
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
ROOT=/vast/djishnu/sanjyot-vast/llm-serving
ENDPOINT="$ROOT/tmp/harness-endpoint.json"

fail() { echo "ERROR: $*" >&2; exit 1; }

# --- Failsafe 1: the harness job must exist. Without it there is nothing to
# tunnel to, and holding GPUs would be pure waste.
[[ -f "$ENDPOINT" ]] || fail "no $ENDPOINT. Start the persistent CPU job first (~/vsc_setup/cpu_long.sh)."
read -r CPU_JOB CPU_NODE SSH_PORT < <(python3 -c "
import json
d = json.load(open('$ENDPOINT'))
print(d['job_id'], d['node'], d['ssh_port'])
") || fail "could not parse $ENDPOINT"

# --- Failsafe 2: that job must still be running. A stale record would send the
# tunnel to a node that no longer hosts the harnesses.
squeue -h -j "$CPU_JOB" -o "%T" 2>/dev/null | grep -q RUNNING \
  || fail "harness job $CPU_JOB is no longer RUNNING; its endpoint record is stale."

# --- Failsafe 3: prove SSH works before loading 172 GiB of weights. This turns
# a 6-minute failure into a 10-second one.
echo "Harness job $CPU_JOB on $CPU_NODE (sshd port $SSH_PORT)."
SSH_OPTS=(-p "$SSH_PORT" -o BatchMode=yes -o StrictHostKeyChecking=accept-new
          -o ConnectTimeout=15 -o ExitOnForwardFailure=yes
          -o ServerAliveInterval=30 -o ServerAliveCountMax=3)
ssh "${SSH_OPTS[@]}" "$CPU_NODE" true \
  || fail "cannot SSH to $CPU_NODE:$SSH_PORT. Check that job $CPU_JOB still runs its sshd."

# --- Failsafe 4: refuse if something already holds port 8000 there, rather than
# silently leaving the harnesses pointed at a stale tunnel.
if ssh "${SSH_OPTS[@]}" "$CPU_NODE" "bash -c 'exec 3<>/dev/tcp/127.0.0.1/8000'" 2>/dev/null; then
  fail "127.0.0.1:8000 on $CPU_NODE is already in use. Another vLLM job is probably tunnelling there; end it first."
fi

# Reverse tunnel: remote 127.0.0.1:8000 -> this node's loopback vLLM.
ssh "${SSH_OPTS[@]}" -N -R 8000:127.0.0.1:8000 "$CPU_NODE" &
TUNNEL_PID=$!
cleanup() {
  echo "Releasing tunnel."
  kill "$TUNNEL_PID" 2>/dev/null || true
  wait "$TUNNEL_PID" 2>/dev/null || true
}
trap cleanup EXIT

# --- Failsafe 5: ExitOnForwardFailure makes ssh exit if the remote bind fails,
# so a still-live process after a short grace period means the forward is real.
sleep 5
kill -0 "$TUNNEL_PID" 2>/dev/null || fail "the reverse tunnel died immediately; the remote port was probably refused."
echo "Tunnel established: ${CPU_NODE}:127.0.0.1:8000 -> $(hostname):8000"

# MTP is on by default here; unset QWEN_MTP_TOKENS or set it to 0 to disable.
export QWEN_MTP_TOKENS="${QWEN_MTP_TOKENS:-3}"
echo "Starting vLLM. The harnesses will return connection errors until it is ready."
bash "$ROOT/serve_rtx.sbatch"
