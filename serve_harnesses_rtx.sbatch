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
#SBATCH --time=00:10:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/logs/serve-harnesses-%j.log
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
export LLM_OPENCODE=1
export LLM_DEEPSEEK=1
exec /vast/djishnu/sanjyot-vast/llm-serving/.venv/bin/python -u serve_with_tailscale.py
