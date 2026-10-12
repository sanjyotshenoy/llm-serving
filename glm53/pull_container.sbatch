#!/bin/bash
# vLLM >= 0.29 is required for GLM-5.3-Flash; the Qwen container is a model-specific build.
#SBATCH --job-name=glm53-container
#SBATCH --clusters=htc
#SBATCH --partition=htc
#SBATCH --qos=htc-htc-n
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving/glm53
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/glm53/logs/container-%j.log
set -euo pipefail
module load apptainer/1.4.0
export APPTAINER_CACHEDIR="$PWD/cache/apptainer" APPTAINER_TMPDIR="${SLURM_TMPDIR:-/tmp}"
mkdir -p containers "$APPTAINER_CACHEDIR"
apptainer pull --disable-cache --sandbox containers/vllm-v0.30.0-rootfs docker://vllm/vllm-openai:v0.30.0
apptainer exec containers/vllm-v0.30.0-rootfs python3 -c "import vllm; print('vllm', vllm.__version__)"
echo COMPLETE
