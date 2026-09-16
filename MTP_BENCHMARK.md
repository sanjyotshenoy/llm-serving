# RTX6K FP8 MTP benchmark — 2026-09-14

**Native MTP with three speculative tokens improved median decode throughput
from 116.60 to 208.08 tokens/s: 1.785×, or 78.5% faster.** Median end-to-end
output throughput improved 1.704×. This is a measured same-node comparison,
not an estimate from another GPU model.

| Metric | MTP disabled | MTP3 |
|---|---:|---:|
| Median engine decode tokens/s | 116.60 | 208.08 |
| Decode rate range across five trials | 116.44–117.58 | 201.73–227.98 |
| Median end-to-end output tokens/s | 111.82 | 190.48 |
| Median time to first visible token | 0.193 s | 0.232 s |
| Model/draft weights per GPU, excluding KV/runtime | 62.63 GiB | 64.14 GiB |
| Observed server startup | 192.03 s | 315.04 s |
| Allocated job duration | 219 s | 337 s |

## Hardware, model and method

- Same node: `gpu-n80`, two RTX PRO 6000 Blackwell Server Edition 96GB GPUs.
  Both allocations reported PIX interconnect and identical CPU/NUMA affinity.
- Same pinned `Qwen/Qwen3.8-Flash-Next-FP8` checkpoint and existing dedicated
  vLLM container; TP2, CPU PLE embedding offload, Triton MoE, text only.
- 32,768 configured context, max eight sequences, graph captures [1,2,4,8],
  prefix caching enabled and eager safetensors loading.
- Five sequential coding-explanation prompts per run, each **2,422 input tokens
  and 512 output tokens**; temperature zero, thinking disabled, ignore_eos true.
  Prompts match across modes, with distinct prefixes between trials.
- Standard chat and tool-call checks precede measurements and passed in both
  modes. First-trial startup-of-request effects remain in raw data; medians
  reduce their influence. Server startup is excluded from throughput rates.
- MTP ran first, then baseline, on the same node. These are sequential runs,
  not randomized interleaved trials or an exhaustive draft-length sweep.

Engine decode throughput is `(completion_tokens - 1) / request_decode_seconds`
from vLLM Prometheus deltas, accepted only for exactly one finished request
with the matching token count. Client streaming measurements independently
agree. End-to-end throughput includes prompt processing and response streaming.

## Draft acceptance and output checks

MTP generated 2,532 draft tokens across 844 draft steps; **1,716 were accepted
(67.77%)**, averaging 2.03 accepted draft tokens per step. This confirms the
speculative path actually ran. The baseline recorded zero speculative tokens.

The complete generated-text hashes differed for all five paired prompts.
Both modes passed simple chat and function-call checks, but this benchmark
**does not establish deterministic equality, losslessness of this particular
runtime/configuration, or coding-task quality**. Floating-point and batching
changes can produce different outputs even with greedy decoding. The speedup
should not be presented as a quality evaluation.

Results apply to this short, single-request, non-thinking workload. Longer
contexts, thinking, tool-heavy sessions and concurrent clients can have different
acceptance rates and speedups. MTP's longer observed startup also matters for
very short Slurm sessions. The normal serving launcher still defaults to MTP off.

## Reproduce

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
# MTP3: completes checks and exits automatically; ten-minute hard limit.
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch benchmark_mtp_rtx.sbatch
# After it finishes, baseline on the same node:
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU QWEN_MTP_TOKENS=0 \
  sbatch --nodelist=GPU_NODE benchmark_mtp_rtx.sbatch
# Compare the two saved results:
.venv/bin/python compare_mtp.py logs/smoke-BASELINE_JOB.json logs/smoke-MTP_JOB.json
```

The MTP option is `--speculative-config '{"method":"mtp","num_speculative_tokens":3}'`.
No new checkpoint download is needed: the existing FP8 checkpoint contains its
MTP weights. Existing serving defaults were not changed by these tests.

## Evidence and resource use

- MTP job **3944551**: COMPLETED, 337 seconds × 2 GPUs.
- Baseline job **3944602**: COMPLETED, 219 seconds × 2 GPUs.
- Total **18.53 GPU-minutes**, with one allocation at a time. Both were confirmed
  released after the tests; no inference server was left running.
- [Comparison JSON](mtp-benchmark-results.json).
- [MTP raw results](logs/smoke-3944551.json), [baseline raw results](logs/smoke-3944602.json).
- Server logs: `logs/server-3944551.log` and `logs/server-3944602.log`.
