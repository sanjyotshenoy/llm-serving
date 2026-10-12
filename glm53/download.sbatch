#!/bin/bash
# Download zai-org/GLM-5.3-Flash (native FP8, 321B, ~328 GB) at a pinned revision. CPU only; resumable.
#SBATCH --job-name=glm53-download
#SBATCH --clusters=htc
#SBATCH --partition=htc
#SBATCH --qos=htc-htc-n
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=16G
#SBATCH --time=12:00:00
#SBATCH --no-requeue
#SBATCH --chdir=/vast/djishnu/sanjyot-vast/llm-serving/glm53
#SBATCH --output=/vast/djishnu/sanjyot-vast/llm-serving/glm53/logs/download-%j.log
set -euo pipefail
export HF_HOME="$PWD/cache/huggingface" HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DOWNLOAD_TIMEOUT=120
/vast/djishnu/sanjyot-vast/llm-serving/.venv/bin/python - <<'PY'
import json
from pathlib import Path
from huggingface_hub import HfApi, snapshot_download
repo, rev = "zai-org/GLM-5.3-Flash", "eb9eb208eb0d988989d07a6a12d0fdeb5f52574a"
dest = Path("weights/GLM-5.3-Flash")
snapshot_download(repo_id=repo, revision=rev, local_dir=dest, max_workers=16, token=False)
info = HfApi().model_info(repo, revision=rev, files_metadata=True, token=False)
bad = [s.rfilename for s in info.siblings if s.size is not None and
       (not (dest / s.rfilename).is_file() or (dest / s.rfilename).stat().st_size != s.size)]
if bad:
    raise SystemExit(f"size mismatch or missing: {bad[:10]}")
Path("weights/VERIFIED.json").write_text(json.dumps({"repo": repo, "revision": rev,
    "files": len(info.siblings), "bytes": sum(s.size or 0 for s in info.siblings)}, indent=2))
print("COMPLETE: GLM-5.3-Flash downloaded and sizes verified", flush=True)
PY
