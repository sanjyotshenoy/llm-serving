# Local LLM Project Memory

Portable context for `/vast/djishnu/sanjyot-vast/llm-serving` only.

- [Runtime and benchmark](runtime_and_benchmarks.md): pinned Qwen deployment,
  measured performance, successful job, and known limitations.
- [Workflow and preferences](workflow_preferences.md): project separation,
  careful GPU use, background downloads, and handoff requirements.

- [Tailscale access](tailscale_access.md): private API proxy, CPU authentication,
  Slurm lifecycle, credential handling, and validation status.

- [OpenCode browser](opencode_web.md): authenticated web UI, local-model config,
  Anthropic/Claude provider enabled but API-key-only in this build (no OAuth
  reachable, tested three ways), private credentials, short combined serving
  jobs, and validation.

- [MTP benchmark](mtp_benchmark.md): paired RTX6K FP8 speculative-decoding
  measurements, acceptance counters, resource use, and limitations.

- [Sun Room demo](sunroom_demo.md): the multi-agent demo on port 7000 — how a turn
  works, the tuning that mattered, and the gated Slack action.

- [Lab-meeting deck](lab_meeting_deck.md): the 17-slide talk on agents, MCP and
  multi-agent orchestration — it lives only as a Claude Artifact, not in this
  repository; structure, the claims it makes, and how to revise it.

- [Multi-agent orchestrator](multiagent_orchestrator.md): the in-progress
  human-in-the-loop system driving agents against revampp in a worktree —
  settled design, the measured `--strict-mcp-config` finding (94k tokens and 62x
  cost per tool-using turn), probe results, and exactly where the build stopped.

- [Orchestrator execution plan](plans/multiagent_orchestrator_plan.md): the
  full milestone plan, copied 2026-10-28 from `~/.claude/plans/staged-nibbling-scroll.md`.

- [Claude Code memory](claude_code_memory/MEMORY.md): verbatim copies (2026-10-28)
  of the auto-memory notes Claude Code kept outside the repo: harness weekly
  expiry, the Codex NFS lock holders (incl. the VS Code extension and ENOLCK
  nodes), the split architecture, MCP token cost, and the pending DSH plugin hub.
  The originals in `~/.claude/projects/` remain the ones Claude Code updates.

Entry points: [Project guide](../PROJECT_GUIDE.md), [Launch instructions](../README.md),
[Initial session notes](../documentation/09-14-2026.md).

- [H200 benchmark](h200_benchmark.md): completed baseline/MTP3 comparison: 129.02 / 264.29 tok/s, 2.048×; all GPUs released.

- [DeepSeek Harness](deepseek_harness.md): installed alongside OpenCode, dual UI launch, local Qwen route, ChatGPT/Codex OAuth path, Anthropic/Claude OAuth path (signed in and validated live 2026-09-15), and persistent citation policy; CPU checks passed, no GPU use.
