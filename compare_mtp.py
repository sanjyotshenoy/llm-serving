"""Compare paired baseline/MTP runs from smoke_check.py without launching jobs."""
import argparse
import json
from pathlib import Path
import statistics

parser = argparse.ArgumentParser()
parser.add_argument('baseline', type=Path)
parser.add_argument('mtp', type=Path)
parser.add_argument('--gpu-label', default='RTX PRO 6000 Blackwell Server Edition 96GB')
parser.add_argument('--output', type=Path, default=Path('mtp-benchmark-results.json'))
args = parser.parse_args()
base = json.loads(args.baseline.read_text())
mtp = json.loads(args.mtp.read_text())
assert base['status'] == mtp['status'] == 'passed'
assert base['mtp_tokens'] == 0 and mtp['mtp_tokens'] > 0
for key in ['node', 'context', 'tensor_parallel', 'ple_cpu_offload', 'partition']:
    assert base[key] == mtp[key], (key, base[key], mtp[key])
assert len(base['benchmark']['trials']) == len(mtp['benchmark']['trials'])
for a, b in zip(base['benchmark']['trials'], mtp['benchmark']['trials']):
    for key in ['trial', 'concurrency', 'prompt_tokens', 'output_tokens']:
        assert a[key] == b[key], (key, a[key], b[key])
    assert 'engine_decode_tokens_per_second' in a and 'engine_decode_tokens_per_second' in b

def summarize(run):
    rows = run['benchmark']['trials']
    rates = [r['engine_decode_tokens_per_second'] for r in rows]
    spec = {key: sum(r.get('speculation', {}).get(key, 0) for r in rows)
            for key in ['draft_steps', 'draft_tokens', 'accepted_draft_tokens']}
    if spec['draft_tokens']:
        spec['acceptance_rate'] = spec['accepted_draft_tokens'] / spec['draft_tokens']
        spec['mean_accepted_draft_tokens_per_step'] = spec['accepted_draft_tokens'] / spec['draft_steps']
    return {'job_id': run['job_id'], 'mtp_tokens': run['mtp_tokens'],
            'median_decode_tokens_per_second': statistics.median(rates),
            'decode_rate_range': [min(rates), max(rates)],
            'median_end_to_end_tokens_per_second': statistics.median(r['end_to_end_output_tokens_per_second'] for r in rows),
            'median_ttft_seconds': statistics.median(r['ttft_seconds'] for r in rows),
            'speculation': spec, 'startup_seconds': run['startup_seconds'],
            'process_elapsed_seconds': run['elapsed_seconds']}

baseline, speculative = summarize(base), summarize(mtp)
speedup = speculative['median_decode_tokens_per_second'] / baseline['median_decode_tokens_per_second']
result = {'model': 'Qwen/Qwen3.8-Flash-Next-FP8', 'node': base['node'],
          'gpu': args.gpu_label, 'gpu_count': 2,
          'tensor_parallel': 2, 'ple_cpu_offload': base['ple_cpu_offload'], 'context_limit': base['context'],
          'settings': {'trials': len(base['benchmark']['trials']), 'prompt_tokens': base['benchmark']['trials'][0]['prompt_tokens'],
                       'output_tokens': base['benchmark']['trials'][0]['output_tokens'], 'concurrency': 1, 'thinking': False, 'temperature': 0},
          'baseline': baseline, 'mtp': speculative, 'decode_speedup': speedup,
          'decode_percent_change': (speedup-1)*100,
          'end_to_end_speedup': speculative['median_end_to_end_tokens_per_second']/baseline['median_end_to_end_tokens_per_second'],
          'identical_output_hashes': sum(a.get('output_sha256') == b.get('output_sha256') for a,b in zip(base['benchmark']['trials'],mtp['benchmark']['trials'])),
          'raw_files': {'baseline': str(args.baseline), 'mtp': str(args.mtp)},
          'limitations': 'Five short synthetic coding-explanation prompts, sequential non-thinking requests. Not a long-context, concurrent, or coding-quality evaluation; output hashes are a diagnostic, not proof of losslessness.'}
args.output.write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, indent=2))
