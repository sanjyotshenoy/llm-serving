#!/bin/bash
#SBATCH --job-name=qwen38-h200-bench
#SBATCH --clusters=gpu
#SBATCH --partition=h200
#SBATCH --account=djishnu
#SBATCH --qos=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=00:10:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/logs/slurm-%j.log
set -euo pipefail
# The submitting session may itself be inside a CPU allocation.
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
module load apptainer/1.4.0
export QWEN_PLE_OFFLOAD=1
export QWEN_MTP_TOKENS=${QWEN_MTP_TOKENS:-3}
export QWEN_BENCHMARK_TRIALS=5
export QWEN_BENCHMARK_OUTPUT_TOKENS=512
hostname
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
nvidia-smi topo -m
# No downloads and no automatic retry; Slurm also kills all children at job end.
srun --kill-on-bad-exit=1 timeout --signal=TERM --kill-after=20s 570s \
  /vast/djishnu/sanjyot-vast/llm-serving/.venv/bin/python -u \
  /vast/djishnu/sanjyot-vast/llm-serving/smoke_check.py

# Compare only after a successful MTP run and its successful paired baseline.
if [[ -n "${QWEN_BASELINE_JOB:-}" && "$QWEN_MTP_TOKENS" != 0 ]]; then
  .venv/bin/python compare_mtp.py "logs/smoke-${QWEN_BASELINE_JOB}.json" \
    "logs/smoke-${SLURM_JOB_ID}.json" --gpu-label "NVIDIA H200 141GB" \
    --output h200-mtp-benchmark-results.json
fi
