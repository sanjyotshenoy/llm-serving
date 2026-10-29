---
name: multiagent-orchestrator
description: The human-in-the-loop multi-agent orchestrator for revampp — design decisions, what was measured on this box, and exactly where the build stopped
---

# Multi-agent orchestrator (in progress)

A long-horizon, human-in-the-loop system that drives several coding agents
against `/vast/djishnu/sanjyot-vast/revampp` in a git worktree, watched and
steered from a browser. **Design is settled and pre-flight is done; no
orchestrator code has been written yet.**

Full plan: [plans/multiagent_orchestrator_plan.md](plans/multiagent_orchestrator_plan.md) (copied from `~/.claude/plans/staged-nibbling-scroll.md`).
That file is the execution reference — read it first.

## Settled decisions

| | |
|---|---|
| Harness | Claude Code for every tool-using agent |
| Planner | Opus 5.5, writes only to `plan/`, never project code |
| Executor A | Opus 5.5, judgement tasks |
| Executor B | `qwen38` via Claude Code → `http://127.0.0.1:8000` |
| Reviewer | `gpt-6.1-sol` via `codex exec --sandbox read-only`, never writes |
| Gate | free rein inside the worktree; approval card for anything leaving it, **plus** refactors/redesigns/breaking changes inside it |
| Scope | objective-agnostic, typed into the UI at launch |
| Budget | auto-pause at wall-clock / turn / spend caps |
| Credentials | `claude setup-token`, one token in `private/`, no credential file in any agent config dir |
| First milestone | the UI on a fake run — no models, no tokens, no cost |

One task = one fresh agent process = one fresh context. No long-lived sessions.

## Measured on this box, 2026-10-16

**The MCP finding, which is the important one.** The turn *after* an agent's
first tool call writes ~94,000 tokens of cache creation, no matter how small the
tool result is (measured against a 14-byte `echo`). This account's MCP server
catalogues are discovered and injected into every tool-using turn.
**`--strict-mcp-config` is mandatory on every agent invocation:**

| `-p --tools Bash`, tool actually called | Total input | Cost |
|---|---:|---:|
| baseline | 102,153 | $0.3814 |
| `--strict-mcp-config` | **9,289** | **$0.0061** |

11× the context, **62× the cost**. Across ~40 executor tasks that is ~$15 versus
~$0.25 of pure overhead.

**Context floors** (`-p`, sonnet, `--setting-sources ''`,
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, unique prompts to defeat the cache):

| Condition | Total input |
|---|---:|
| `Read,Glob,Grep`, no tool call | 5,455 |
| `Read,Write,Edit,Glob,Grep,Bash`, no tool call | 7,435 |
| `Bash` actually called, no `--strict-mcp-config` | 102,153 |
| `Bash` actually called, with it | **9,289** |

A prompt that never invokes a tool costs a fifth of one that does, so **any floor
assertion must exercise a real tool call** or it certifies a budget that does not
hold. This caught me out once already.

**Other probe results:**

- `CLAUDE_CONFIG_DIR` **works**: a relocated dir received `.claude.json`,
  `projects/`, `sessions/`, `state/` and the transcript; `~/.claude` mtimes were
  byte-identical before and after. Four agents can hold private state.
- A `PreToolUse` command hook with `"timeout": 600` **blocked a tool call for a
  measured 310.0 s**, returned `allow`, and the call proceeded with
  `subtype: success`. The 300 s bounded hold is viable. Hooks cost **1 token**.
- `autoCompactEnabled: false` is **untested** — proving it needs a context large
  enough to compact. The `PreCompact` hook is the backstop.

Probe scaffolding, if it survives: the session scratchpad's `probe/` directory
(hook script, settings file, isolated `cfg/`).

## Where it stopped

Done: Phase 0.1–0.4 (f045 record, revampp curated commit `519b661`, harness
resized to 16 CPU / 64 GB, probes). Not started: every line of orchestrator code.

Next is **Milestone 1** — `orchestrator_store.py` + `orchestrator_config.py`,
then `orchestrator_server.py` + `orchestrator_page.py` driven by a `fake_run.py`
that emits every event type on a timer, then approvals + `gate-client`. It needs
no GPU, no token and no money. Milestone 1 is done when two tabs show identical
transcripts, a slept laptop replays from `Last-Event-ID`, several approval cards
resolve independently, the fail-closed timeout fires, Stop releases every blocked
waiter instantly, and the feed stays bounded after 10,000 synthetic events.

Still outstanding from pre-flight: `benchmark_client.py` at concurrency 1, 2, 4,
6, 8. This project has only ever measured concurrency 1, and the orchestrator's
semaphore sizing against `--max-num-seqs 8` is guesswork until it is run. Needs
a GPU job.

## Things that will bite

- The orchestrator reuses the Tailscale `--demo` listener on port 7000, so **the
  Sun Room and the orchestrator are mutually exclusive**. No Go rebuild needed.
- `serve_with_tailscale.py` tears down the whole stack when **any** child exits,
  so a *successfully finished* orchestrator would kill vLLM, OpenCode and
  DeepSeek. It must never exit, must be omitted from the watch-loop predicate,
  and gets a restart shim.
- revampp's `PROJECT_GUIDE.md` is 70 KB and auto-loads as `CLAUDE.md`. Disable it
  and supply a ≤8 KB distilled charter instead.
- Three concurrent Claude Code processes on one subscription will contend on rate
  limits. Sustained 429s mean serialise, not raise caps.
- A third codex binary exists: the daemon used
  `~/.codex/packages/standalone/current/bin/codex` v0.154.0, distinct from
  `~/.local/bin/codex` v0.157.1 and the VS Code extension's v0.162.0-alpha. Pin
  by absolute path.

Related: [[sunroom_demo]], [[llm-serving-split-architecture]]
