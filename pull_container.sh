#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
module load apptainer/1.4.0
export APPTAINER_CACHEDIR="$PWD/cache/apptainer"
export APPTAINER_TMPDIR="$PWD/tmp"
export APPTAINER_NOHTTPS=0
apptainer pull --disable-cache --sandbox containers/qwen38-rootfs docker://vllm/vllm-openai:qwen38-flash-next
