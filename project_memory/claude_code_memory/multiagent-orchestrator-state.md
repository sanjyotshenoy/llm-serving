---
name: multiagent-orchestrator-state
description: Where the revampp multi-agent orchestrator build stopped on 2026-10-16 and what to pick up first
metadata:
  node_type: memory
  type: project
  originSessionId: 12bcba2f-73c8-43f0-8eda-691dd1695432
  modified: 2026-10-16T06:42:40.969Z
---

Building a human-in-the-loop multi-agent orchestrator in
`/vast/djishnu/sanjyot-vast/llm-serving` that drives Opus/Qwen/GPT-6 agents
against `revampp` in a git worktree, watched in a browser.

**Execution plan:** `/ihome/djishnu/svs64/.claude/plans/staged-nibbling-scroll.md`
**Durable design + measurements:** `llm-serving/project_memory/multiagent_orchestrator.md`

Read both before resuming. The plan is detailed enough to execute from cold.

**Done (2026-10-16):** the whole of Phase 0. revampp got a curated 95-path commit
(`519b661`, not pushed) so a worktree starts from a defined HEAD; the harness job
was resized to 16 CPU / 64 GB; and the probes settled `CLAUDE_CONFIG_DIR`
relocation, a 310 s `PreToolUse` hook hold, and the `--strict-mcp-config` finding
(see [[mcp-injection-token-cost]]).

**Not started:** every line of orchestrator code.

**Pick up at Milestone 1** — the UI driven by a `fake_run.py` that emits every
event type on a timer. No GPU, no token, no money. Sanjyot specifically chose to
see and critique the interface before any real agent runs, so this milestone is
the deliverable, not a stepping stone.

Still outstanding from pre-flight: `benchmark_client.py` at concurrency 1–8
(needs a GPU job; the project has only ever measured concurrency 1), and
`claude setup-token`, which only Sanjyot can run and which is not needed until
real agents start.

**Two traps recorded in the plan that cost real time to find:** a worktree must
not symlink `output/` or `input/` wholesale (228 and 143 tracked files — one
`git add -A` then stages ~371 deletions), and the orchestrator must never exit,
because `serve_with_tailscale.py` tears down vLLM, OpenCode and DeepSeek when any
child exits.

Related: [[mcp-injection-token-cost]], [[harness-job-weekly-expiry]]
