#!/bin/bash
# Submit the persistent harness job (cpu_long.sh) with the Sun Room multi-agent
# demo enabled on Tailscale port 7000, at the larger size the demo and the
# orchestrator need. Run it directly (./cpu_long_demo.sh), not through sbatch:
# command-line sbatch options override cpu_long.sh's #SBATCH lines.
if [[ -n "${SLURM_JOB_ID:-}" ]]; then
  echo "run ./cpu_long_demo.sh directly, not via sbatch; it submits cpu_long.sh itself." >&2
  exit 1
fi
cd "$(dirname "$0")"
exec sbatch --cpus-per-task 16 --mem=64G --export=ALL,LLM_DEMO=1 cpu_long.sh
