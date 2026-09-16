#!/bin/bash
#SBATCH --job-name=qwen38-harnesses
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
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/logs/serve-harnesses-%j.log
#
# Longer interactive serving session for both harnesses, with MTP speculative
# decoding. Override the length at submission, e.g.
#   sbatch --time=04:00:00 serve_harnesses_session_rtx.sbatch
# qos=short permits up to one day. Longer requests queue behind reservations
# and backfill far less readily than the ten-minute jobs.
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU

# Only one Tailscale identity may run at a time. If a sibling serving job is
# already up (e.g. an RTX and an H200 request both backfilled), stand down
# immediately rather than duplicating the shared tailscaled state.
# A deliberate handover: LLM_SUPERSEDE names an older serving job this one is
# meant to replace. Verify it is really the user's own serving job before
# signalling it, then wait for the identity to be released.
if [[ -n "${LLM_SUPERSEDE:-}" ]]; then
  ident=$(squeue -M gpu -h -j "$LLM_SUPERSEDE" -o "%u %j" 2>/dev/null | tail -1)
  if [[ "$ident" == "$USER qwen38-harnesses" ]]; then
    echo "Superseding serving job $LLM_SUPERSEDE."
    scancel -M gpu "$LLM_SUPERSEDE" || true
    for _ in $(seq 1 60); do
      squeue -M gpu -h -j "$LLM_SUPERSEDE" -o "%T" 2>/dev/null | grep -q . || break
      sleep 2
    done
  else
    echo "Not superseding $LLM_SUPERSEDE: it is not a running $USER qwen38-harnesses job (got: ${ident:-none})." >&2
  fi
fi

peer=$(squeue -M gpu -u "$USER" -h -t RUNNING -n qwen38-harnesses -o "%i" 2>/dev/null | grep -vx "$SLURM_JOB_ID" | head -1 || true)
if [[ -n "$peer" ]]; then
  echo "Serving job $peer is already running; exiting so the shared Tailscale identity is not duplicated." >&2
  exit 0
fi

# Derive the session lifetime from this job's actual Slurm end time so the proxy
# always stops before Slurm's hard kill, whatever --time was requested.
margin=300
fallback=570
remaining=""
end=$(scontrol show job "$SLURM_JOB_ID" 2>/dev/null | grep -oP 'EndTime=\K\S+' | head -1 || true)
if [[ -n "$end" && "$end" != "Unknown" ]]; then
  end_epoch=$(date -d "$end" +%s 2>/dev/null || true)
  if [[ -n "$end_epoch" ]]; then
    remaining=$(( end_epoch - $(date +%s) - margin ))
  fi
fi
if [[ -z "$remaining" || "$remaining" -le 0 ]]; then
  echo "Could not derive the Slurm end time; using the ${fallback}s default." >&2
  remaining=$fallback
fi
export LLM_SESSION_DURATION="${remaining}s"
printf 'Session lifetime: %ss (Slurm end %s, %ss safety margin).\n' "$remaining" "${end:-unknown}" "$margin"

export LLM_OPENCODE=1
export LLM_DEEPSEEK=1
# MTP3 speculative decoding, validated on this hardware by job 3944551.
export QWEN_MTP_TOKENS=3
exec /vast/djishnu/sanjyot-vast/llm-serving/.venv/bin/python -u serve_with_tailscale.py
