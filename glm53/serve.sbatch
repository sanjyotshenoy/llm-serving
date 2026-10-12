#!/bin/bash
# Serve GLM-5.3-Flash (FP8, TP4) on 4x H200 and reverse-tunnel it to 127.0.0.1:8001 on the
# harness node (Qwen keeps 8000). Settings follow the vLLM recipe; thinking cannot be disabled
# (reasoning parser separates it). Submit only after weights/VERIFIED.json and the container exist.
#SBATCH --job-name=glm53-vllm-tunnel
#SBATCH --clusters=gpu
#SBATCH --partition=h200
#SBATCH --account=djishnu
#SBATCH --qos=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=32
#SBATCH --mem=384G
#SBATCH --time=10:00:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving/glm53
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/glm53/logs/serve-%j.log
set -euo pipefail
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_GPU
module load apptainer/1.4.0
fail() { echo "ERROR: $*" >&2; exit 1; }
test -f weights/VERIFIED.json || fail "weights not verified"
test -d containers/vllm-v0.30.0-rootfs/.singularity.d || fail "container missing"
ENDPOINT=/vast/djishnu/sanjyot-vast/llm-serving/tmp/harness-endpoint.json
read -r CPU_NODE SSH_PORT < <(python3 -c "import json; d=json.load(open('$ENDPOINT')); print(d['node'], d['ssh_port'])")
SSH_OPTS=(-p "$SSH_PORT" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15
          -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3)
ssh "${SSH_OPTS[@]}" "$CPU_NODE" true || fail "cannot reach harness node $CPU_NODE:$SSH_PORT"
if ssh "${SSH_OPTS[@]}" "$CPU_NODE" "bash -c 'exec 3<>/dev/tcp/127.0.0.1/8001'" 2>/dev/null; then
  fail "port 8001 already in use on $CPU_NODE"
fi
PORT=$(python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()")
ssh "${SSH_OPTS[@]}" -N -R "8001:127.0.0.1:$PORT" "$CPU_NODE" &
TUNNEL_PID=$!
trap 'kill $TUNNEL_PID 2>/dev/null || true' EXIT INT TERM HUP
sleep 5; kill -0 "$TUNNEL_PID" || fail "reverse tunnel died"
echo "Tunnel: $CPU_NODE:127.0.0.1:8001 -> $(hostname):$PORT"
mkdir -p cache/{huggingface,triton,vllm,cuda,torchinductor}
srun --kill-on-bad-exit=1 apptainer exec --nv --cleanenv --bind "$PWD:$PWD" \
  --env "HF_HOME=$PWD/cache/huggingface" --env HF_HUB_OFFLINE=1 --env TRANSFORMERS_OFFLINE=1 \
  --env "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES" --env "TRITON_CACHE_DIR=$PWD/cache/triton" \
  --env "VLLM_CACHE_ROOT=$PWD/cache/vllm" --env "XDG_CACHE_HOME=$PWD/cache" \
  --env "CUDA_CACHE_PATH=$PWD/cache/cuda" --env "TORCHINDUCTOR_CACHE_DIR=$PWD/cache/torchinductor" \
  containers/vllm-v0.30.0-rootfs \
  vllm serve "$PWD/weights/GLM-5.3-Flash" --served-model-name glm53 --host 127.0.0.1 --port "$PORT" \
    --tensor-parallel-size "${GLM_TP:-4}" --kv-cache-dtype fp8_e4m3 --max-model-len 131072 --max-num-seqs 16 \
    --gpu-memory-utilization 0.90 --enable-prefix-caching --reasoning-parser glm47 \
    --limit-mm-per-prompt '{"image":0,"video":0}' \
    --speculative-config '{"method":"mtp","num_speculative_tokens":5}'
