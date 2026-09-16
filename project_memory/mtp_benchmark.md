# RTX6K FP8 MTP benchmark

User requested measured MTP speedup on 2026-09-14. Runs use the existing pinned
Qwen3.8-Flash-Next-FP8 checkpoint and container, TP2 on two RTX PRO 6000 Blackwell
96GB GPUs, CPU PLE offload, 32K configured context, max eight sequences, Triton
MoE, eager safetensors loading, text only. No weights/runtime downloads needed:
checkpoint contains the MTP tensors and the installed runtime supports its
native MTP implementation.

Measurement: five sequential coding-explanation requests per configuration,
2,422 input tokens, 512 output tokens, temperature zero, thinking disabled,
ignore_eos enabled, distinct prompt prefixes, identical prompts across runs.
Existing chat/tool checks provide initial warmup. Native vLLM decode counters
are checked against exact request/token deltas, with client SSE timing as a
cross-check. Added speculative draft-step, draft-token and accepted-token
counters, plus full-output SHA256 diagnostics. Same-node comparison is enforced
by compare_mtp.py. Serving defaults remain without speculative decoding.

MTP-3 job 3944551 on gpu-n80 COMPLETED in 337 seconds (11.233 GPU-minutes).
Startup 315.04 seconds, model+draft weights 64.14 GiB/GPU. Median engine decode
208.078 tokens/s; median end-to-end output 190.483 tokens/s. Aggregate draft
acceptance 67.7725%. All five trials, chat and parsed function-call checks passed.
Raw evidence: logs/smoke-3944551.json, logs/server-3944551.log.

After confirming the first allocation was released, submitted paired baseline
3944602 pinned to gpu-n80 with QWEN_MTP_TOKENS=0. It uses the same benchmark
script, resources, prompts and output lengths; awaiting completion. Each job
has a ten-minute hard limit and stops immediately after measurements. No
concurrent allocations and no serving process is left after a benchmark.

New entry point: benchmark_mtp_rtx.sbatch (MTP3 by default; set QWEN_MTP_TOKENS=0
for the baseline). Existing benchmark_client.py and smoke_check.py now accept
optional benchmark/MTP settings while preserving their original defaults.
compare_mtp.py creates the final comparison after both successful runs exist.
This measures short, sequential non-thinking generation, not long-context or
concurrent inference, general code quality, or an exhaustive choice of draft
length. Output hashes alone are not proof of losslessness.

Paired baseline 3944602 COMPLETED in 219 seconds (7.30 GPU-minutes), on gpu-n80
with matching PIX topology and CPU affinity. Baseline median decode 116.5961
versus MTP3 208.0780 tokens/s: **1.784605× / +78.4605%**. End-to-end 111.8188
versus 190.4834 tokens/s: **1.703501×**. TTFT medians 0.192835 / 0.232422 s.
MTP adds 1.51 GiB model/draft weights per GPU. Five paired output hashes differ;
this is not a deterministic-equality or coding-quality validation. Report scope
and this diagnostic honestly. Both jobs released; total **18.533 GPU-minutes**.
Full report: MTP_BENCHMARK.md; structured results: mtp-benchmark-results.json.
Serving remains MTP-off until a user requests a configuration change.
