# Memory index

- [Pending: install the DSH plugin hub](pending-dsh-plugin-hub.md) — user-requested next-session task, with the pnpm prerequisite and the restart cost
- [llm-serving split architecture](llm-serving-split-architecture.md) — harnesses run persistently on CPU; GPU jobs carry only vLLM and reverse-tunnel to them
- [Codex NFS lock holders](codex-nfs-lock-holders.md) — reading doctor output to tell a live cross-node lock from real corruption, and who holds it
- [Harness job expires weekly](harness-job-weekly-expiry.md) — the six-day limit, what changes on restart, and the order GPU jobs depend on
- [Lab-meeting deck](lab-meeting-deck.md) — the agents/MCP/orchestration talk; lives only as an Artifact, with its link and structure
- [Multi-agent orchestrator: build state](multiagent-orchestrator-state.md) — where the revampp orchestrator stopped and what to pick up first
- [MCP injection token cost](mcp-injection-token-cost.md) — spawned Claude Code costs ~94k extra tokens per tool-using turn without --strict-mcp-config
