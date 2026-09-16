"""One bounded, local-only startup/chat/tool-call check; always stop the server."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
job_id = os.environ.get('SLURM_JOB_ID', '')
if not job_id or not (ROOT / 'weights/VERIFIED.json').is_file():
    raise SystemExit('Requires a Slurm allocation and verified local weights.')
if not (ROOT / 'containers/qwen38-rootfs').is_dir():
    raise SystemExit('Container missing.')
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
base = f'http://127.0.0.1:{port}'
result = {'job_id': job_id, 'status': 'starting', 'context': 32768, 'tensor_parallel': 2, 'partition': os.environ.get('SLURM_JOB_PARTITION'), 'ple_cpu_offload': os.environ.get('QWEN_PLE_OFFLOAD', '0') == '1'}
mtp_tokens = int(os.environ.get('QWEN_MTP_TOKENS', '0'))
if mtp_tokens not in range(0, 9):
    raise SystemExit('QWEN_MTP_TOKENS must be between 0 and 8.')
result['mtp_tokens'] = mtp_tokens
result['node'] = socket.gethostname()
started = time.monotonic()
cmd = ['apptainer', 'exec', '--nv', '--cleanenv',
       '--bind', f'{ROOT}:{ROOT}',
       '--env', f'HF_HOME={ROOT}/cache/huggingface',
       '--env', f'VLLM_PLE_CPU_OFFLOAD={os.environ.get("QWEN_PLE_OFFLOAD", "0")}',
       '--env', 'HF_HUB_OFFLINE=1', '--env', 'TRANSFORMERS_OFFLINE=1',
       '--env', f'CUDA_VISIBLE_DEVICES={os.environ["CUDA_VISIBLE_DEVICES"]}',
       '--env', f'TRITON_CACHE_DIR={ROOT}/cache/triton',
       '--env', f'VLLM_CACHE_ROOT={ROOT}/cache/vllm',
       '--env', f'XDG_CACHE_HOME={ROOT}/cache',
       '--env', f'CUDA_CACHE_PATH={ROOT}/cache/cuda',
       '--env', f'TORCHINDUCTOR_CACHE_DIR={ROOT}/cache/torchinductor',
       str(ROOT / 'containers/qwen38-rootfs'),
       'vllm', 'serve', str(ROOT / 'weights/Qwen3.8-Flash-Next-FP8'),
       '--served-model-name', 'qwen38', '--host', '127.0.0.1', '--port', str(port),
       '--tensor-parallel-size', '2', '--moe-backend', 'triton',
       '--safetensors-load-strategy', 'eager',
       '--gpu-memory-utilization', '0.85', '--max-model-len', '32768',
       '--max-num-seqs', '8', '--enable-prefix-caching',
       '--limit-mm-per-prompt', '{"image":0,"video":0}',
       '--compilation-config', '{"cudagraph_capture_sizes":[1,2,4,8],"max_cudagraph_capture_size":8}',
       '--no-enable-flashinfer-autotune', '--enable-auto-tool-choice',
       '--tool-call-parser', 'qwen3_xml', '--reasoning-parser', 'qwen3']

if mtp_tokens:
    cmd += ['--speculative-config', json.dumps({'method': 'mtp', 'num_speculative_tokens': mtp_tokens})]

def request(path, data=None, timeout=5):
    payload = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(base + path, data=payload,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)

def interrupted(signum, frame):
    raise RuntimeError(f'Interrupted by signal {signum}')

signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)
process = None
try:
    with (ROOT / f'logs/server-{job_id}.log').open('w') as log:
        process = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        while time.monotonic() - started < 480:
            if process.poll() is not None:
                raise RuntimeError(f'Server exited during startup: {process.returncode}')
            try:
                models = request('/v1/models')
                if any(m.get('id') == 'qwen38' for m in models.get('data', [])):
                    break
            except (OSError, ValueError, urllib.error.URLError):
                pass
            time.sleep(3)
        else:
            raise TimeoutError('Startup deadline reached (480 seconds); no automatic retry.')
        result['startup_seconds'] = round(time.monotonic() - started, 2)
        options = {'model': 'qwen38', 'temperature': 0,
                   'chat_template_kwargs': {'enable_thinking': False}}
        t0 = time.monotonic()
        response = request('/v1/chat/completions', {
            **options, 'max_tokens': 64,
            'messages': [{'role': 'user', 'content': 'Reply with exactly: local inference works'}]
        }, timeout=45)
        content = response['choices'][0]['message'].get('content', '')
        if not content or 'local inference works' not in content.lower():
            raise RuntimeError(f'Unexpected chat result: {content!r}')
        result['chat_seconds'] = round(time.monotonic() - t0, 2)
        result['chat'] = response
        response = request('/v1/chat/completions', {
            **options, 'max_tokens': 128,
            'messages': [{'role': 'user', 'content': 'Use the add tool to calculate 2 plus 3. Call the tool now.'}],
            'tools': [{'type': 'function', 'function': {
                'name': 'add', 'description': 'Add two integers.',
                'parameters': {'type': 'object', 'properties': {'a': {'type': 'integer'}, 'b': {'type': 'integer'}},
                               'required': ['a', 'b'], 'additionalProperties': False}}}],
            'tool_choice': 'auto'
        }, timeout=45)
        calls = response['choices'][0]['message'].get('tool_calls', [])
        if not calls or calls[0]['function']['name'] != 'add':
            raise RuntimeError(f'Missing parsed tool call: {response}')
        arguments = json.loads(calls[0]['function']['arguments'])
        if sorted([arguments.get('a'), arguments.get('b')]) != [2, 3]:
            raise RuntimeError(f'Unexpected tool arguments: {arguments}')
        result['tool_call'] = response
        from benchmark_client import benchmark
        result['benchmark'] = benchmark(base,
            count=int(os.environ.get('QWEN_BENCHMARK_TRIALS', '3')),
            output_tokens=int(os.environ.get('QWEN_BENCHMARK_OUTPUT_TOKENS', '256')),
            mtp_tokens=mtp_tokens)
        if mtp_tokens and not any(row.get('speculation', {}).get('draft_tokens', 0) > 0
                                  for row in result['benchmark']['trials']):
            raise RuntimeError('MTP requested but no speculative draft tokens were measured.')
        result['status'] = 'passed'
except Exception as exc:
    result['status'] = 'failed'
    result['error'] = f'{type(exc).__name__}: {exc}'
finally:
    if process is not None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
    result['elapsed_seconds'] = round(time.monotonic() - started, 2)
    (ROOT / f'logs/smoke-{job_id}.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2), flush=True)
raise SystemExit(0 if result['status'] == 'passed' else 1)
