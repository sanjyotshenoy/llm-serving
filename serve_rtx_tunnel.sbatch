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
# Advisory only. This job runs on the gpu cluster while the harness job lives on
# htc, and cross-cluster squeue is not dependable from a compute node: it can
# return nothing even for a healthy job. The SSH check below is the real
# liveness test, since the harness job's sshd dies with the job.
if squeue -M all -h -j "$CPU_JOB" -o "%T" 2>/dev/null | grep -q RUNNING; then
  echo "Harness job $CPU_JOB confirmed RUNNING."
else
  echo "note: could not confirm job $CPU_JOB via squeue from this cluster; relying on the SSH check."
fi

# --- Failsafe 3: prove SSH works before loading 172 GiB of weights. This turns
# a 6-minute failure into a 10-second one.
echo "Harness job $CPU_JOB on $CPU_NODE (sshd port $SSH_PORT)."
SSH_OPTS=(-p "$SSH_PORT" -o BatchMode=yes -o StrictHostKeyChecking=accept-new
          -o ConnectTimeout=15 -o ExitOnForwardFailure=yes
          -o ServerAliveInterval=30 -o ServerAliveCountMax=3)
ssh "${SSH_OPTS[@]}" "$CPU_NODE" true \
  || fail "cannot SSH to $CPU_NODE:$SSH_PORT. The harness job $CPU_JOB is most likely gone or its sshd stopped; restart the persistent CPU job."

# --- Failsafe 4: first-to-start-wins. Several of these jobs may sit queued on
# different partitions so that whichever the scheduler reaches first gives a
# session. Exactly one may serve, because they share the harness node's port
# 8000. This job therefore either CLAIMS the slot and cancels its still-queued
# siblings, or stands down cleanly (exit 0, not a failure) if another is serving.
# Set LLM_RACE=0 to keep the siblings and only stand down.
stand_down() {
  echo "Standing down: $*"
  echo "Another vLLM session already holds 127.0.0.1:8000 on $CPU_NODE."
  exit 0
}

# LLM_TAKEOVER=1 inverts the default: instead of standing down when another
# session is live, end it and take over. Use it to upgrade a running session onto
# better hardware. Only ever targets this user's own RUNNING qwen38-vllm-tunnel
# jobs, verified by name and owner before signalling.
if [[ "${LLM_TAKEOVER:-0}" == "1" ]]; then
  incumbents=$(squeue -M gpu -h -u "$USER" -n qwen38-vllm-tunnel -t RUNNING -o "%i" 2>/dev/null | grep -vx "$SLURM_JOB_ID" || true)
  for inc in $incumbents; do
    ident=$(squeue -M gpu -h -j "$inc" -o "%u %j" 2>/dev/null | tail -1)
    if [[ "$ident" == "$USER qwen38-vllm-tunnel" ]]; then
      echo "Taking over from running session $inc."
      scancel -M gpu "$inc" || true
    else
      echo "note: not cancelling $inc, it is not a running $USER qwen38-vllm-tunnel job (got: ${ident:-none})." >&2
    fi
  done
  if [[ -n "$incumbents" ]]; then
    for _ in $(seq 1 60); do
      squeue -M gpu -h -u "$USER" -n qwen38-vllm-tunnel -t RUNNING -o "%i" 2>/dev/null | grep -vx "$SLURM_JOB_ID" | grep -q . || break
      sleep 2
    done
  fi
fi

# A handover leaves the outgoing tunnel holding the port for a few seconds, so
# allow a short grace period before concluding another session is really live.
grace=60
waited=0
while ssh "${SSH_OPTS[@]}" "$CPU_NODE" "bash -c 'exec 3<>/dev/tcp/127.0.0.1/8000'" 2>/dev/null; do
  if [[ "$waited" -ge "$grace" ]]; then
    stand_down "port 8000 still busy after ${grace}s"
  fi
  [[ "$waited" == 0 ]] && echo "Port 8000 busy on $CPU_NODE; allowing ${grace}s in case a previous session is tearing down."
  sleep 10
  waited=$((waited + 10))
done
[[ "$waited" == 0 ]] || echo "Port released after ${waited}s."

# Atomic claim, so two jobs starting in the same instant cannot both proceed.
# mkdir either succeeds or fails; it never half-creates.
CLAIM="$ROOT/tmp/vllm-session.claim"
if ! mkdir "$CLAIM" 2>/dev/null; then
  holder=$(cat "$CLAIM/job" 2>/dev/null || true)
  if [[ -n "$holder" ]] && squeue -M gpu -h -j "$holder" -o "%T" 2>/dev/null | grep -q RUNNING; then
    stand_down "job $holder holds the session claim"
  fi
  echo "note: clearing a stale claim from job ${holder:-unknown}."
  rm -rf "$CLAIM"
  mkdir "$CLAIM" 2>/dev/null || stand_down "could not take the session claim"
fi
echo "$SLURM_JOB_ID" > "$CLAIM/job"
# EXIT alone does not fire when Slurm cancels the job, so name the signals too.
trap 'rm -rf "$CLAIM"' EXIT INT TERM HUP
echo "Session claim taken by job $SLURM_JOB_ID."

# Won the race: cancel our own still-queued siblings so they do not start later,
# find the port taken and waste their slot. Only PENDING jobs, only this job
# name, only this user - never anything else.
if [[ "${LLM_RACE:-1}" == "1" ]]; then
  siblings=$(squeue -M gpu -h -u "$USER" -n qwen38-vllm-tunnel -t PENDING -o "%i" 2>/dev/null | grep -vx "$SLURM_JOB_ID" || true)
  if [[ -n "$siblings" ]]; then
    for sib in $siblings; do
      echo "Cancelling queued sibling job $sib (this session won the race)."
      scancel -M gpu "$sib" || true
    done
  fi
fi

# --- Failsafe 5: GPU compute nodes are shared, so port 8000 here may belong to
# another user's job. Bind vLLM to whatever local port is free and tunnel that;
# the harness side always sees 8000, so nothing downstream changes.
QWEN_PORT=$(python3 -c "
import socket
for p in (8000, 0):
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', p))
        print(s.getsockname()[1]); s.close(); break
    except OSError:
        s.close()
")
[[ -n "$QWEN_PORT" ]] || fail "could not find a free local port for vLLM."
export QWEN_PORT
[[ "$QWEN_PORT" == "8000" ]] || echo "note: local port 8000 is taken on $(hostname); using $QWEN_PORT instead."

# Reverse tunnel: remote 127.0.0.1:8000 -> this node's loopback vLLM.
ssh "${SSH_OPTS[@]}" -N -R "8000:127.0.0.1:$QWEN_PORT" "$CPU_NODE" &
TUNNEL_PID=$!
cleanup() {
  echo "Releasing tunnel and session claim."
  [[ -n "${VLLM_PID:-}" ]] && kill "$VLLM_PID" 2>/dev/null || true
  kill "$TUNNEL_PID" 2>/dev/null || true
  wait "$TUNNEL_PID" 2>/dev/null || true
  rm -rf "$CLAIM"
}
trap cleanup EXIT INT TERM HUP

# --- Failsafe 5: ExitOnForwardFailure makes ssh exit if the remote bind fails,
# so a still-live process after a short grace period means the forward is real.
sleep 5
kill -0 "$TUNNEL_PID" 2>/dev/null || fail "the reverse tunnel died immediately; the remote port was probably refused."
echo "Tunnel established: ${CPU_NODE}:127.0.0.1:8000 -> $(hostname):$QWEN_PORT"

# MTP is on by default here; unset QWEN_MTP_TOKENS or set it to 0 to disable.
export QWEN_MTP_TOKENS="${QWEN_MTP_TOKENS:-3}"
echo "Starting vLLM. The harnesses will return connection errors until it is ready."
# Run vLLM in the background and wait on it. Bash defers trap handling until the
# current FOREGROUND command returns, so running this in the foreground means a
# Slurm TERM/KILL at the time limit never runs the cleanup traps and the session
# claim leaks. With wait, signals are handled immediately.
bash "$ROOT/serve_rtx.sbatch" &
VLLM_PID=$!
wait "$VLLM_PID"
