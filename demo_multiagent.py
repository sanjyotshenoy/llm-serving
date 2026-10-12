#!/usr/bin/env python3
"""Demonstrate several agents collaborating on one local vLLM instance.

Stage 1 fans out: N specialist agents answer different facets of a shared
question concurrently. Stage 2 fans in: a synthesiser agent receives all their
answers and produces the decision. A background sampler reads vLLM's own
metrics throughout, so the concurrency is evidenced rather than claimed.

Run it where the endpoint resolves (the harness node):
    python3 demo_multiagent.py
    python3 demo_multiagent.py --base http://127.0.0.1:8000 --model qwen38
"""
import argparse, json, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

SPECIALISTS = [
    ("hardware",  "You assess GPU memory fit. Be concrete and brief.",
     "GLM-5.3-Flash is 305.8 GiB of FP8 weights. At TP4 that is 82 GiB/GPU. "
     "An H200 has 141 GiB, an RTX6000 Blackwell 96 GiB, and vLLM is run at 0.90 "
     "memory utilisation. Which hardware can host it, and how much room is left "
     "for KV cache? Answer in under 60 words."),
    ("scheduling", "You assess HPC queue feasibility. Be concrete and brief.",
     "On this cluster a 4-GPU H200 job is estimated to start in ~10 hours; an "
     "8-GPU RTX6K job in ~3 days because 3 of 9 RTX6K nodes are down or draining. "
     "A 2-GPU H200 job starts within minutes. What does that imply for which "
     "configuration to attempt? Answer in under 60 words."),
    ("kernels",   "You assess CUDA kernel compatibility. Be concrete and brief.",
     "A model uses MLA attention with qk_rope_head_dim = 0 (pure NoPE). vLLM's "
     "FP8 MLA kernel fp8_ds_mla requires pe_dim == 64. Serving failed with "
     "'pe_dim must be 64 for fp8_ds_mla' and with 'MLA kv_data_type torch.uint8 "
     "is not supported'. What is the fix? Answer in under 60 words."),
    ("integration", "You assess serving/harness integration. Be concrete and brief.",
     "One vLLM instance already serves a 262,144-context model on port 8000 with "
     "max_num_seqs 8 and a KV cache of 3.45M tokens. A second model would need "
     "its own 4 GPUs and port. What is the integration cost of adding it versus "
     "keeping one model? Answer in under 60 words."),
]

QUESTION = "Should we serve GLM-5.3-Flash alongside Qwen, or stick with Qwen alone?"


def chat(base, model, system, user, max_tokens=220, timeout=300):
    body = json.dumps({
        "model": model, "max_tokens": max_tokens, "temperature": 0,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(f"{base}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return (d["choices"][0]["message"]["content"].strip(),
            d.get("usage", {}), time.monotonic() - t0)


def sample_metrics(base, stop, out, interval=0.25):
    """Record vLLM's own view of concurrency while the agents run."""
    while not stop.is_set():
        try:
            with urllib.request.urlopen(f"{base}/metrics", timeout=5) as r:
                text = r.read().decode()
            running = waiting = kv = 0.0
            for line in text.splitlines():
                if line.startswith("vllm:num_requests_running{"): running = float(line.rsplit(" ", 1)[1])
                elif line.startswith("vllm:num_requests_waiting{"): waiting = float(line.rsplit(" ", 1)[1])
                elif line.startswith("vllm:kv_cache_usage_perc{"): kv = float(line.rsplit(" ", 1)[1])
            out.append((time.monotonic(), running, waiting, kv))
        except Exception:
            pass
        stop.wait(interval)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="qwen38")
    a = ap.parse_args()

    samples, stop = [], threading.Event()
    sampler = threading.Thread(target=sample_metrics, args=(a.base, stop, samples), daemon=True)
    sampler.start()

    print(f"Question: {QUESTION}\n")
    print(f"Stage 1 — {len(SPECIALISTS)} specialists running CONCURRENTLY on one vLLM instance")
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(SPECIALISTS)) as ex:
        futures = {ex.submit(chat, a.base, a.model, sys, usr): name
                   for name, sys, usr in SPECIALISTS}
        results = {}
        for f in futures:
            pass
        for f, name in futures.items():
            text, usage, secs = f.result()
            results[name] = text
            print(f"\n  [{name}]  {secs:5.1f}s  {usage.get('completion_tokens','?')} out-tokens")
            print("   " + text.replace("\n", "\n   ")[:400])
    stage1 = time.monotonic() - t0

    print(f"\nStage 2 — synthesiser receives all {len(results)} answers (fan-in)")
    brief = "\n\n".join(f"[{k}]\n{v}" for k, v in results.items())
    verdict, usage, secs = chat(
        a.base, a.model,
        "You decide between options using only the analyses given. Be decisive and brief.",
        f"{QUESTION}\n\nSpecialist analyses:\n\n{brief}\n\n"
        "Give a one-line recommendation, then at most three bullets of justification.",
        max_tokens=320)
    print(f"\n  [synthesiser]  {secs:5.1f}s")
    print("   " + verdict.replace("\n", "\n   "))

    stop.set(); sampler.join(timeout=2)
    peak_run = max((s[1] for s in samples), default=0)
    peak_wait = max((s[2] for s in samples), default=0)
    peak_kv = max((s[3] for s in samples), default=0)
    print("\n" + "=" * 62)
    print("Evidence from vLLM's own metrics (not inferred):")
    print(f"  peak concurrent requests in engine : {peak_run:.0f}")
    print(f"  peak queued (over max_num_seqs)    : {peak_wait:.0f}")
    print(f"  peak KV cache usage                : {peak_kv*100:.2f}%")
    print(f"  stage 1 wall time (4 agents)       : {stage1:.1f}s")
    print(f"  samples taken                      : {len(samples)}")
    print("=" * 62)


if __name__ == "__main__":
    main()
