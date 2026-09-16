"""Download a pinned checkpoint without CUDA; reruns resume partial files."""
import json
import os
from pathlib import Path

root = Path(__file__).resolve().parent
os.environ['HF_HOME'] = str(root / 'cache/huggingface')
os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN'] = '1'
os.environ['HF_HUB_DISABLE_XET'] = '1'
os.environ['HF_HUB_DOWNLOAD_TIMEOUT'] = '120'
from huggingface_hub import snapshot_download

manifest = json.loads((root / 'model-manifest.json').read_text())
dest = root / 'weights/Qwen3.8-Flash-Next-FP8'
snapshot_download(repo_id=manifest['repo_id'], revision=manifest['revision'],
                  local_dir=dest, max_workers=4, token=False)
errors = []
for entry in manifest['files']:
    path = dest / entry['path']
    if not path.is_file() or path.stat().st_size != entry['size']:
        errors.append(entry['path'])
if errors:
    raise RuntimeError(f'Missing files or size mismatches: {errors}')
(root / 'weights/VERIFIED.json').write_text(json.dumps({
    'revision': manifest['revision'], 'total_bytes': manifest['total_bytes'],
    'file_count': len(manifest['files']), 'verification': 'all manifest file sizes; HF transfer validation'
}, indent=2) + '\n')
print('COMPLETE: all pinned model files downloaded and sizes verified.', flush=True)
