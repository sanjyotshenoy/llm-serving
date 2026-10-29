---
name: mcp-injection-token-cost
description: Spawning Claude Code as a subprocess on this account costs ~94k extra tokens per tool-using turn unless --strict-mcp-config is passed
metadata:
  node_type: memory
  type: project
  originSessionId: 12bcba2f-73c8-43f0-8eda-691dd1695432
  modified: 2026-10-16T06:42:26.773Z
---

Measured 2026-10-16 on Pitt CRC. When `claude -p` is driven as a subprocess, the
turn **after its first tool call** writes ~94,000 tokens of cache creation —
regardless of how small the tool result is. It was measured against a tool result
of 14 bytes (`echo OK`). The cause is this account's MCP server catalogues being
discovered and injected into every tool-using turn.

`--strict-mcp-config` removes it. Same prompt, same `--tools Bash`:

| | Total input | Cost |
|---|---:|---:|
| baseline | 102,153 | $0.3814 |
| `--strict-mcp-config` | 9,289 | $0.0061 |

11x the context and **62x the cost** on a trivial command.

**Why this is easy to miss:** a prompt that never invokes a tool costs ~7k with
identical flags. Validating a context budget with a "reply with OK" prompt
reports a comfortable number and certifies a budget that collapses the moment the
agent does real work. **Any floor measurement must exercise a real tool call.**

Companion flags worth setting on any spawned agent here:
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` (revampp's `PROJECT_GUIDE.md` is 70 KB and
auto-loads as `CLAUDE.md`), `--setting-sources ''`, `DISABLE_AUTOUPDATER=1`, and
a per-agent `CLAUDE_CONFIG_DIR` on node-local `/scratch` — the last is confirmed
to relocate `.claude.json`, `projects/`, `sessions/`, `state/` and transcripts,
leaving `~/.claude` untouched.

Related: [[multiagent-orchestrator-state]], [[llm-serving-split-architecture]]
