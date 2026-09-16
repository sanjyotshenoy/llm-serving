# Validated Runtime and Benchmark

Validated 2026-09-14; raw evidence is `logs/smoke-3933102.json` and
`benchmark-results.json` in the project root.

- Model: `Qwen/Qwen3.8-Flash-Next-FP8`.
- Revision: `236dfdf285828023ca3bcd3f37366c58a3469b13`.
- Download: 144 files, 185,563,783,577 bytes; `weights/VERIFIED.json` confirms
  expected sizes after Hugging Face transfer checks, not a separate hash audit.
- Runtime: Apptainer `containers/qwen38-rootfs`; dedicated image
  `vllm/vllm-openai:qwen38-flash-next`, digest in `container-manifest.json`.
- vLLM `0.1.dev20073+g8e685d198`, PyTorch `2.13.0+cu130`, sm_120 supported.
- Successful hardware: two RTX PRO 6000 Blackwell Server Edition 96GB GPUs,
  same node `gpu-n82`, TP2, Triton MoE, CPU N-gram embedding offload.
- Text-only model weights: 62.63 GiB/GPU, excluding caches/other runtime memory.
- Service: 32,768 context, max eight sequences, graph captures [1,2,4,8], prefix
  caching enabled, MTP disabled. Use eager safetensors loading on NFS.
- Tool parser `qwen3_xml`, reasoning parser `qwen3`.
- Median engine decode: 116.5238 tokens/s; client decode: 116.5483 tokens/s;
  end-to-end output rate: 107.4669 tokens/s; median visible TTFT: 0.192 seconds.
- Three trials, concurrency one, each 2,422 prompt / 256 generated tokens,
  thinking disabled and distinct prompt prefixes.
- Job 3933102 completed in 207 seconds; startup 192 seconds. Chat and parsed
  function-call checks passed. All initial attempts total 21 GPU-minutes.

Operational fixes: clear inherited SLURM_MEM_PER_CPU/SLURM_MEM_PER_GPU when
using per-node memory; keep 480-second startup / 570-second watchdog guards
inside a ten-minute allocation; reduce graph warmup to small batches. Use the
unpacked Apptainer sandbox directly instead of waiting for slow SIF compression.

TP3 fails the two-QSA-KV-head divisibility rule. Initial N-gram implementation
has no pipeline parallel support. H200 was considered but not tested.
The serving script preserves default thinking; benchmark requests disable it.
A full OpenCode agent session, Codex Responses integration, long-context quality,
and thinking-mode task latency remain unvalidated.

All jobs were released at the validated handoff; query Slurm for current state.

Follow-up MTP comparison completed on 2026-09-14: native MTP3 measured 208.08
versus 116.60 baseline decode tokens/s on the same two-RTX6K node (1.785×).
Five sequential 2,422-input/512-output non-thinking trials, 67.77% draft
acceptance; see mtp_benchmark.md and MTP_BENCHMARK.md for details/limitations.
Separately, authenticated OpenCode-to-Qwen message checks now pass; earlier
notes about unvalidated full integration describe the initial deployment.
