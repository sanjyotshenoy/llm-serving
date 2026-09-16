"""Small sequential streaming benchmark; reports observed rates, not GPU kernel timing."""
import hashlib
import json
import statistics
import time
import urllib.request


def engine_metrics(base):
    names = {'vllm:request_generation_tokens_count': 'requests',
             'vllm:request_generation_tokens_sum': 'tokens',
             'vllm:request_decode_time_seconds_sum': 'decode_seconds',
             'vllm:spec_decode_num_drafts_total': 'draft_steps',
             'vllm:spec_decode_num_draft_tokens_total': 'draft_tokens',
             'vllm:spec_decode_num_accepted_tokens_total': 'accepted_draft_tokens'}
    result = {v: 0.0 for v in names.values()}
    with urllib.request.urlopen(base + '/metrics', timeout=5) as response:
        for line in response.read().decode().splitlines():
            if not line or line.startswith('#'):
                continue
            fields = line.split()
            name = fields[0].split('{', 1)[0]
            if name in names:
                result[names[name]] += float(fields[-1])
    return result


def benchmark(base, count=3, output_tokens=256, mtp_tokens=0):
    rows = []
    # Flush statistics from the preceding chat/tool checks before sampling.
    for _ in range(30):
        if engine_metrics(base)["requests"] >= 2:
            break
        time.sleep(0.2)
    for trial in range(count):
        # Distinct first text avoids prefix-cache reuse between measured requests.
        context = '\n'.join(f'Item {i}: x = {i}; y = x + 1; assert y > x.' for i in range(100))
        prompt = (f'Benchmark trial {trial}: read this small program listing.\n{context}\n'
                  'Explain the loop invariants and suggest readable Python refactorings. '
                  'Continue explaining in detail.')
        body = {'model': 'qwen38', 'messages': [{'role': 'user', 'content': prompt}],
                'temperature': 0, 'max_tokens': output_tokens, 'ignore_eos': True,
                'chat_template_kwargs': {'enable_thinking': False},
                'stream': True, 'stream_options': {'include_usage': True}}
        req = urllib.request.Request(base + '/v1/chat/completions',
                                     data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
        metrics_before = engine_metrics(base)
        t0 = time.perf_counter()
        first = last = None
        parts = []
        usage = None
        finish_reason = None
        with urllib.request.urlopen(req, timeout=60) as response:
            for line in response:
                if not line.startswith(b'data: '):
                    continue
                raw = line[6:].strip()
                if raw == b'[DONE]':
                    break
                event = json.loads(raw)
                if event.get('error'):
                    raise RuntimeError(event['error'])
                if event.get('usage'):
                    usage = event['usage']
                for choice in event.get('choices', []):
                    delta = choice.get('delta', {})
                    content = delta.get('content') or delta.get('reasoning_content') or ''
                    if content:
                        now = time.perf_counter()
                        if first is None:
                            first = now
                        last = now
                        parts.append(content)
                    if choice.get('finish_reason'):
                        finish_reason = choice['finish_reason']
        end = time.perf_counter()
        if not usage or first is None or last is None or last <= first:
            raise RuntimeError('Missing token usage or a measurable streaming interval')
        n = usage['completion_tokens']
        if n != output_tokens:
            raise RuntimeError(f'Expected {output_tokens} generated tokens, got {n}')
        row = {'trial': trial + 1, 'concurrency': 1, 'prompt_tokens': usage['prompt_tokens'],
               'output_tokens': n, 'ttft_seconds': first - t0,
               'stream_decode_seconds': last - first, 'total_seconds': end - t0,
               'observed_decode_tokens_per_second': (n - 1) / (last - first),
               'end_to_end_output_tokens_per_second': n / (end - t0),
               'finish_reason': finish_reason, 'output_preview': ''.join(parts)[:240],
               'output_sha256': hashlib.sha256(''.join(parts).encode()).hexdigest()}
        metrics_after = engine_metrics(base)
        for _ in range(30):
            if metrics_after['requests'] > metrics_before['requests']:
                break
            time.sleep(0.2)
            metrics_after = engine_metrics(base)
        request_delta = metrics_after['requests'] - metrics_before['requests']
        token_delta = metrics_after['tokens'] - metrics_before['tokens']
        decode_delta = metrics_after['decode_seconds'] - metrics_before['decode_seconds']
        if request_delta == 1 and token_delta == n and decode_delta > 0:
            row['engine_decode_seconds'] = decode_delta
            row['engine_decode_tokens_per_second'] = (n - 1) / decode_delta
        spec = {key: metrics_after[key] - metrics_before[key] for key in ('draft_steps', 'draft_tokens', 'accepted_draft_tokens')}
        if spec['draft_tokens'] > 0:
            spec['acceptance_rate'] = spec['accepted_draft_tokens'] / spec['draft_tokens']
            spec['mean_accepted_draft_tokens_per_step'] = spec['accepted_draft_tokens'] / spec['draft_steps'] if spec['draft_steps'] else None
            row['speculation'] = spec
        rows.append(row)
        print('BENCHMARK ' + json.dumps(row), flush=True)
    engine_rates = [r['engine_decode_tokens_per_second'] for r in rows if 'engine_decode_tokens_per_second' in r]
    return {'trials': rows,
            'median_engine_decode_tokens_per_second': statistics.median(engine_rates) if engine_rates else None,
            'median_observed_decode_tokens_per_second': statistics.median(r['observed_decode_tokens_per_second'] for r in rows),
            'median_end_to_end_output_tokens_per_second': statistics.median(r['end_to_end_output_tokens_per_second'] for r in rows),
            'engine_measurement': '(completion_tokens - 1) / delta vllm:request_decode_time_seconds_sum; accepted only when exactly one request and matching token count are observed',
            'measurement': '(completion_tokens - 1) / (last visible stream delta time - first visible stream delta time); client-observed approximation; includes API/stream behavior',
            'settings': {'concurrency': 1, 'thinking': False, 'output_tokens': output_tokens,
                         'prefix_caching': True, 'distinct_prompt_prefixes': True, 'mtp': mtp_tokens > 0, 'num_speculative_tokens': mtp_tokens}}
