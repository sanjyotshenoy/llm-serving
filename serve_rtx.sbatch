#!/bin/bash
#SBATCH --job-name=qwen38-serve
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
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/logs/serve-%j.log
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
module load apptainer/1.4.0
# Context length. 262144 is the checkpoint's max_position_embeddings; going
# beyond it would need RoPE/YaRN scaling that this checkpoint does not ship.
# Optional MTP speculative decoding; off by default to keep the validated serving default.
mtp_args=()
if [[ "${QWEN_MTP_TOKENS:-0}" != "0" ]]; then
  if ! [[ "${QWEN_MTP_TOKENS}" =~ ^[1-8]$ ]]; then
    echo "QWEN_MTP_TOKENS must be between 0 and 8." >&2
    exit 1
  fi
  mtp_args=(--speculative-config "{\"method\":\"mtp\",\"num_speculative_tokens\":${QWEN_MTP_TOKENS}}")
  printf 'MTP speculative decoding enabled: %s draft tokens.\n' "${QWEN_MTP_TOKENS}"
fi
# Writable compile/runtime caches. Defaults to this tree; serve_standalone.sbatch
# points it at the submitting user's own directory, since only the owner can
# write here and other users read the weights and container read-only.
CACHE="${LLM_CACHE_DIR:-$PWD/cache}"
mkdir -p "$CACHE"
cache_bind=()
[[ "$CACHE" == "$PWD"/* ]] || cache_bind=(--bind "$CACHE:$CACHE")
test -f weights/VERIFIED.json
test -d containers/qwen38-rootfs/.singularity.d
hostname
printf 'Endpoint on allocated node: http://127.0.0.1:8000/v1\n'
srun --kill-on-bad-exit=1 apptainer exec --nv --cleanenv \
  --bind "$PWD:$PWD" "${cache_bind[@]}" \
  --env "HF_HOME=$CACHE/huggingface" \
  --env HF_HUB_OFFLINE=1 --env TRANSFORMERS_OFFLINE=1 \
  --env VLLM_PLE_CPU_OFFLOAD=1 \
  --env "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES" \
  --env "TRITON_CACHE_DIR=$CACHE/triton" \
  --env "VLLM_CACHE_ROOT=$CACHE/vllm" \
  --env "XDG_CACHE_HOME=$CACHE" \
  --env "CUDA_CACHE_PATH=$CACHE/cuda" \
  --env "TORCHINDUCTOR_CACHE_DIR=$CACHE/torchinductor" \
  containers/qwen38-rootfs \
  vllm serve "$PWD/weights/Qwen3.8-Flash-Next-FP8" \
    --served-model-name qwen38 --host 127.0.0.1 --port "${QWEN_PORT:-8000}" \
    --tensor-parallel-size 2 --moe-backend triton \
    --safetensors-load-strategy eager \
    --gpu-memory-utilization 0.85 --max-model-len "${QWEN_MAX_MODEL_LEN:-262144}" \
    --max-num-seqs 8 --enable-prefix-caching \
    --limit-mm-per-prompt '{"image":0,"video":0}' \
    --compilation-config '{"cudagraph_capture_sizes":[1,2,4,8],"max_cudagraph_capture_size":8}' \
    --no-enable-flashinfer-autotune \
    --enable-auto-tool-choice --tool-call-parser qwen3_xml --reasoning-parser qwen3 \
    "${mtp_args[@]}"
