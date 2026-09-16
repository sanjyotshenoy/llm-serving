# H200 MTP benchmark — queued 2026-09-14

User requested a two-H200 benchmark with and without MTP. All 16 H200 GPUs
were allocated at submission; the scheduler estimated 2026-09-15 06:58 Eastern
for the baseline, subject to change. No H200 performance result exists yet.

- Baseline job: 3945322, QWEN_MTP_TOKENS=0.
- MTP3 job: 3945341, afterok:3945322, kill-on-invalid-dep=yes.
- Both pinned to gpu-n89, two H200s, 32 CPUs, 256 GiB host RAM, ten-minute
  hard limit each, no requeue. Never simultaneous; stop after measurements.
- Upper bound: 40 GPU-minutes total; queue wait consumes no GPU allocation.
- Same pinned checkpoint/container and benchmark as RTX6K: TP2, Triton MoE,
  32K context, max eight sequences, five sequential 2,422-input/512-output
  non-thinking requests, temperature zero. Chat/tool checks before timing.
- H200 embedding CPU offload disabled to use its larger VRAM. Both H200 runs
  match, but RTX6K comparison includes this configuration difference.
- H200 execution remains unvalidated until the jobs pass. Cold kernel startup
  or memory fit can fail; inspect evidence before any bounded retry.

Entry point: benchmark_mtp_h200.sbatch. Slurm snapshots the script on submission;
baseline was submitted before the optional comparison footer was added, which
is only needed by the MTP job. The MTP job automatically runs compare_mtp.py
on both raw files and writes h200-mtp-benchmark-results.json if both pass.
Raw results: logs/smoke-3945322.json and logs/smoke-3945341.json; server and
Slurm logs use the same job IDs. GPU names, VRAM, driver and topology are logged.
compare_mtp.py now accepts --gpu-label and reads offload from the actual run,
while preserving the RTX label default. Python AST and shell syntax passed.

Check completion and top-level allocation use (do not double-count steps):

```bash
squeue -M gpu -j 3945322,3945341
sacct -M gpu -j 3945322,3945341 -X --format=JobID,State,ElapsedRaw,AllocTRES,NodeList
```

After completion, summarize medians/acceptance, compare against RTX6K 116.596
baseline / 208.078 MTP3 tokens/s, record actual GPU-minutes, and verify release.
Do not claim identical output or coding quality from the short speed benchmark.

## Correction after first H200 attempt

Baseline 3945322 FAILED after 423 seconds (14.1 GPU-minutes). With PLE CPU
embedding offload disabled, compiler autotuning requested another 23.84 GiB
when only 2.95 GiB was free (136.85 GiB already used per GPU). Dependent MTP
3945341 was CANCELLED without allocation. Both releases verified.
H200 pair topology was NV18; driver 595.91.07, NVIDIA H200 143771 MiB reported.

After inspecting the failure, switched benchmark_mtp_h200.sbatch to
QWEN_PLE_OFFLOAD=1, matching the RTX6K configuration, and submitted baseline
3945533 then dependent MTP3 3945534. Both remain two GPUs, gpu-n89, ten-minute
caps, no requeue. New results will be logs/smoke-3945533.json and
logs/smoke-3945534.json. Automatic comparison target unchanged.
The previous no-offload plan and job IDs above are historical.

Baseline 3945533 passed: median engine decode 129.0177 tokens/s, five trials,
startup 417.06 seconds. Allocation released; dependent MTP3 3945534 started
on gpu-n89. Both report NV18 inter-GPU topology. CPU affinity differs slightly
between allocations, so this is same-node rather than identical CPU placement.
MTP measurement is pending at this intermediate entry.

## H200 comparison completed

Both corrected jobs COMPLETED and released: 3945533 baseline (450 seconds),
3945534 MTP3 (485 seconds), gpu-n89/NV18. Median native decode 129.0177 versus
264.2856 tokens/s, 2.04845× (+104.84%). MTP acceptance 65.6636%. H200 gains over
RTX6K: 10.65% baseline, 27.01% MTP. End-to-end 122.61 / 228.15 tokens/s.
Same CPU embedding offload as RTX6K; CPU affinity differs slightly across
H200 runs. No H200-specific tuning or code-quality validation. Five output
hashes differ. Total H200 usage including failed no-offload attempt: 45.27
GPU-minutes; successful pair 31.17. Empty GPU queue verified. Serving defaults
unchanged. Full report: H200_MTP_BENCHMARK.md; structured results:
h200-mtp-benchmark-results.json. Prior pending entries are historical.
