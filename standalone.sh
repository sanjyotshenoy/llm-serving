#!/bin/bash
# Run your own Qwen3.8 session from this tree's shared weights and container.
# For any member of the djishnu group; jobs run under your own Slurm user.
#
#   standalone.sh start [sbatch options]   queue one session (rtx6k, 4 h default)
#                                          e.g. --time=08:00:00 or --partition=h200
#   standalone.sh race  [sbatch options]   queue on rtx6k AND h200; the first to
#                                          start serves and cancels the other
#   standalone.sh status                   your jobs and the endpoint record
#   standalone.sh tunnel [local_port]      forward localhost:<local_port> (default
#                                          8000) to your session, in the foreground
#   standalone.sh stop                     cancel your standalone sessions
#
# State (logs, caches, endpoint.json) lives in $LLM_STATE_DIR, default
# ~/.llm-serving. See STANDALONE.md.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="${LLM_STATE_DIR:-$HOME/.llm-serving}"
RECORD="$STATE/endpoint.json"
NAME=qwen38-standalone
# Inherited from an interactive allocation, these conflict with the job's --mem.
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU

submit() {
  mkdir -p "$STATE/logs"
  chmod 700 "$STATE"
  sbatch --output="$STATE/logs/vllm-%j.log" \
    --export="ALL,LLM_SERVING_ROOT=$ROOT,LLM_STATE_DIR=$STATE" \
    "$@" "$ROOT/serve_standalone.sbatch"
}

field() {
  python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$RECORD" "$1"
}

cmd="${1:-}"
[[ $# -gt 0 ]] && shift
case "$cmd" in
  start)
    submit "$@"
    echo "Log: $STATE/logs/vllm-<jobid>.log. Loading weights takes about 5 minutes."
    ;;
  race)
    submit --partition=rtx6k "$@"
    submit --partition=h200 "$@"
    ;;
  status)
    squeue -M gpu -u "$USER" -n "$NAME" -o '%.10i %.8P %.9T %.10M %.10l %R'
    if [[ -f "$RECORD" ]]; then cat "$RECORD"; echo; else echo "No endpoint record at $RECORD."; fi
    ;;
  tunnel)
    [[ -f "$RECORD" ]] || { echo "No endpoint record; is a session running? ($0 status)" >&2; exit 1; }
    local_port="${1:-8000}"
    node=$(field node); port=$(field port)
    echo "Forwarding http://127.0.0.1:$local_port/v1 -> $node (Ctrl-C to stop)."
    exec ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=30 -L "$local_port:127.0.0.1:$port" "$node"
    ;;
  stop)
    scancel -M gpu -u "$USER" -n "$NAME"
    ;;
  *)
    sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
