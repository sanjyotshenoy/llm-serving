# H200 versus RTX6K: FP8 MTP benchmark

Completed 2026-09-14. Qwen/Qwen3.8-Flash-Next-FP8, pinned local checkpoint
and vLLM container, two GPUs, TP2, Triton MoE, CPU PLE embedding offload,
32,768 context limit, maximum eight sequences, text only. Five sequential
2,422-input/512-output requests, thinking disabled, temperature zero.

| Hardware | MTP off decode tok/s | MTP3 decode tok/s | MTP speedup |
|---|---:|---:|---:|
| 2 RTX PRO 6000 Blackwell Server 96GB | 116.60 | 208.08 | 1.785× |
| 2 H200 141GB | 129.02 | 264.29 | 2.048× |

H200 is 10.65% faster without MTP and 27.01% faster with MTP in these tests.
H200 MTP acceptance: 1,702 / 2,592 draft tokens = 65.66%.
H200 end-to-end output rates: 122.61 baseline / 228.15 MTP3 tokens/s.
Median time to first token: 0.225 / 0.314 seconds. Startup: 417.06 / 462.05
seconds. Model/draft weights: 62.63 / 64.14 GiB per GPU.

Baseline 3945533 and MTP3 3945534 both COMPLETED on gpu-n89. Both used NV18
GPU links, but CPU affinity differed slightly between allocations. RTX6K
results came from gpu-n80 with PIX links. These are whole-system measurements,
not isolated GPU memory-bandwidth tests or a tuned H200 performance ceiling.

Native decode rate is (output tokens - 1) divided by matching single-request
vLLM decode-time metric deltas, cross-checked with client streaming. Chat/tool
checks precede measurements; first-trial shape JIT can remain. Medians include
all five trials. All paired output hashes differed. This short synthetic test
does not establish deterministic equality, coding quality, long-context or
concurrent performance. Serving defaults remain unchanged (MTP off).

The first no-offload H200 attempt (3945322) failed during compilation with
CUDA OOM: 23.84 GiB allocation requested with 2.95 GiB free. Its dependent
MTP job 3945341 was cancelled without allocation. Corrected runs use the
same CPU offload setting as RTX6K. Each job had a ten-minute hard limit and
stopped immediately after the benchmark, with no overlapping allocations.

| Job | Outcome | Allocation seconds | GPU-minutes |
|---|---|---:|---:|
| 3945322 | Failed, no-offload OOM | 423 | 14.10 |
| 3945341 | Dependency cancelled | 0 | 0 |
| 3945533 | Baseline completed | 450 | 15.00 |
| 3945534 | MTP3 completed | 485 | 16.17 |

Total H200 allocation use including the failed attempt: **45.27 GPU-minutes**.
Successful pair: 31.17 GPU-minutes. Empty user GPU queue and all releases
verified after completion. No server remains from these benchmarks.

Evidence: [structured comparison](h200-mtp-benchmark-results.json),
[raw baseline](logs/smoke-3945533.json), [raw MTP](logs/smoke-3945534.json).
Reproduction script: benchmark_mtp_h200.sbatch; set QWEN_MTP_TOKENS=0 or 3.
