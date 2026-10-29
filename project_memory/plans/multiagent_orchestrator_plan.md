# Multi-agent orchestrator for revampp long-horizon work

## Context

Sanjyot wants a human-in-the-loop multi-agent system that works a long-horizon
research task in `revampp` over a ~12-hour session, with Opus planning, Opus and
Qwen executing, and GPT-6 reviewing. He watches it in a browser, interrupts when
it misbehaves, and approves anything risky before it happens. Nothing in the
existing `revampp` checkout may be touched, agents must not clobber each other's
documentation and memory updates, and **agent context must stay flat over the
whole run** rather than growing until compaction mangles it.

Everything needed already exists in `llm-serving`: the Sun Room is a working
stdlib SSE multi-agent server with a confirmation gate, the harness job is a
persistent CPU allocation with a Tailscale-exposed port, and the native
Anthropic endpoint on vLLM (validated 2026-10-12) means Claude Code can drive
the local Qwen with no proxy. This is an assembly job, not a from-scratch build.

**Scope note:** this plan builds the framework and proves it on one low-risk
revampp task. It is deliberately objective-agnostic — the objective and task
list are typed into the UI at launch.

---

## Decisions already made (do not revisit)

| Decision | Choice |
|---|---|
| Harness | Claude Code for every tool-using agent |
| Planner | Opus 5.5, writes only to `plan/`, never touches project code |
| Executor A | Opus 5.5, judgement tasks |
| Executor B | `qwen38` via Claude Code → `http://127.0.0.1:8000` |
| Reviewer | `gpt-6.1-sol` via `codex exec --sandbox read-only`, never writes |
| Gate | Free rein inside the worktree; card for anything leaving it, **plus** refactors / redesigns / breaking changes inside it |
| Scope | Objective-agnostic; objective typed at launch |
| Budget | Auto-pause at wall-clock / turn / spend caps |
| Repo | Git worktree of revampp; bulk data symlinked in, writes gated |
| Commit | Curated commit on revampp `main`, **not pushed** |
| Agent job | Well-resourced CPU job; compute-heavy work goes to separate jobs |
| Credentials | `claude setup-token` → one long-lived token in `private/`; no credential file in any agent config dir |
| First milestone | The UI, driven by a fake run — no models, no tokens, no cost |

---

## Architecture

```
  6-day CPU harness job (htc, 16 CPU / 64 GB)
  ├─ serve_with_tailscale.py ──┬─ Tailscale proxy  :7000 ─────▶ browser
  │                            ├─ OpenCode :4096, DeepSeek :3080
  │                            └─ orchestrator_server.py  (loopback :7000)
  │                                  │
  │                                  ├── claude -p  planner    (Opus)
  │                                  ├── claude -p  exec_a     (Opus)
  │                                  ├── claude -p  exec_b     (qwen38 → :8000)
  │                                  └── codex exec reviewer   (gpt-6.1-sol, read-only)
  │                                         │
  │                                  gate.sock (unix, 0600) ◀── gate-client hook
  │                                         │
  └─ reverse tunnel :8000 ◀── 12-hour GPU job (2× RTX6K, vLLM)

  worktree: /vast/djishnu/sanjyot-vast/revampp-agent-wt/<run_id>
            real code/ docs/ memory/ ; ~730 shadow symlinks to bulk data
```

One task = one fresh agent process = one fresh context. There is no long-lived
agent session.

---

## Phase 0 — Pre-flight (do first, in order)

**0.1 Record the f045-092 finding.** Write
`project_memory/project_scaffold_cdr_definitions.md` in revampp plus a `MEMORY.md`
bullet, and a matching auto-memory record. The uncommitted
`input/scaffolds/f045-092/f045-092.yaml` redefines Kabat CDRs — HCDR3 `101..138`
(38 aa) → `98..120` (23 aa), HCDR2 18 aa → 17 aa, and the three light chains.
The old 38-residue HCDR3 was wrong, so **any BoltzGen campaign run against the
old spec was redesigning ~15 framework residues it should not have**. Record
which campaigns are affected. This is the single most consequential thing the
audit turned up and it is currently written down nowhere.

**0.2 Curated commit on revampp `main`, not pushed.** 95 paths. Stage
path-explicitly — never `git add -A`, which would sweep 69 untracked entries
because `.gitignore` un-ignores `output/*/scripts/*.sh` and friends.

Derive the 72 conda fixes from `git diff --name-only`, which can only list
tracked-modified paths:

```bash
git diff --name-only -z -- 'output/*/rfab/scripts/run_{rfd,mpnn,rf2}.sh' > fixes.nul
tr -d -c '\0' < fixes.nul | wc -c      # must print 72
git add --pathspec-from-file=fixes.nul --pathspec-file-nul
```

Then explicitly: `CLAUDE.md` (100644→120000 typechange), `PROJECT_GUIDE.md`,
`documentation/INDEX.md`, `project_memory/MEMORY.md`, `documentation/09-12-2026.md`,
`09-13-2026.md`, `10-16-2026.md` (new), `code/23`–`code/29`,
`code/utils/receptor_volume.py`, the 3 new memory records + the 2 from 0.1, and
the three substantive data fixes: `input/antigens/x31/x31_trimer.cif`,
`input/scaffolds/f045-092/f045-092.yaml`, and its campaign copy.

Excluded and left dirty: `ROSETTA_CRASH.log`, `maxit.log`, `tunnel_cpu*.log`,
the 0-byte `code/03_Boltzgen_test.ipynb`, 6 untracked `papers/*.pdf` + 1 `.xls`,
the modified `papers/proteo-r1.pdf` (binary swap, no provenance — leave dirty,
do **not** `git restore`), `figures/presentation/` (9 MB), `input/complexes/`,
`input/rfab_input/targets_hlt/`, and 67 untracked `output/` campaign dirs.

Verify before committing:
```bash
git diff --cached --name-only | wc -l    # 95
git diff --cached --name-only | grep -E 'ROSETTA|tunnel_cpu|^papers/|maxit' && echo ABORT
```

**0.3 Resize and restart the harness job.** Edit `~/vsc_setup/cpu_long.sh` to
`--cpus-per-task 16 --mem=64G` (backup first). The `htc-htc-l` QOS has no CPU or
memory ceiling; 16/64 fits on every htc node shape so it backfills fast, which
matters for a 6-day hold.

```bash
sbatch ~/vsc_setup/cpu_long.sh
```

Do **not** clear `tmp/harness-endpoint.json` by hand — `start_harnesses_cpu.sh`
Failsafe 2 sees job `11846788` is TIMEOUT and clears it. Do **not** `scancel
11957223`; that 6-hour `tunnel_cpu` job is the node this session runs on.

Wait for the record's `job_id` to equal the new job, then verify.

**0.4 Probes — DONE 2026-10-16.** Results:

- **(a) `CLAUDE_CONFIG_DIR` works.** A relocated config dir received
  `.claude.json`, `projects/`, `sessions/`, `state/` and the session transcript;
  `~/.claude` mtimes were byte-identical before and after. Credentials must be
  copied in (or `CLAUDE_CODE_OAUTH_TOKEN` used, which is the chosen route).
- **(b) Hooks can block for 310 s.** A `PreToolUse` command hook with
  `"timeout": 600` held the tool call for a measured 310.0 s, returned `allow`,
  and the call proceeded with `subtype: success` and no denials. The 300 s
  bounded hold is viable. A 20 s hold also worked, so the 15 s "default" does not
  apply when `timeout` is set. Hooks themselves cost **1 token**.
- **(c) `autoCompactEnabled: false` NOT tested** — proving it needs a context big
  enough to compact. The `PreCompact` hook is the backstop regardless.
- **Unplanned, and the most valuable result: the 94k MCP injection.** See
  Phase 4 and the context-budget section.

Still to do: `benchmark_client.py` at concurrency 1, 2, 4, 6, 8 — this project
has only ever measured concurrency 1, and it needs the GPU job up.

**0.5 Mint the agent token — Sanjyot runs this, I cannot.** Not needed until
Phase 4 (the fake-run milestone spends no tokens), so it can wait:

```bash
claude setup-token          # interactive; prints a long-lived OAuth token
```

Store it as `private/claude-token.env` (mode 600; `private/` is already
git-ignored) holding `CLAUDE_CODE_OAUTH_TOKEN=...`, sourced by the launcher
alongside `slack.env`. All three Claude agents then run with a per-agent
`CLAUDE_CONFIG_DIR` on `/scratch` containing **no** `.credentials.json` at all —
no refresh, no race, no NFS write. The token value never appears in a log, an
event, a prompt or the UI.

---

## Phase 1 — Worktree and the shadow tree

Outside the repo, so main's scripts cannot descend into it and `git clean -xdf`
cannot delete it:

```bash
git -C /vast/djishnu/sanjyot-vast/revampp worktree add \
    /vast/djishnu/sanjyot-vast/revampp-agent-wt/<run_id> -b mao/<run_id> main
```

**Do not symlink `input/` or `output/` wholesale.** They hold 143 and 228
tracked files; a directory symlink makes git report ~371 deletions, and the
first reflexive `git add -A` stages them — destroying the 72 conda fixes just
committed. It also breaks every diff-based signal the semantic gate depends on.

**The shadow rule**, applied from the repo root:

> If `git ls-files -- P` is empty, create `<worktree>/P` as an absolute symlink
> to `/vast/djishnu/sanjyot-vast/revampp/P`. Otherwise `mkdir -p` and recurse.

~730 symlinks: 692 under `output/`, 27 under `input/`, 1 for `models/` (46 GB,
zero tracked files), the rest under `papers/` and `figures/`. Every tracked file
stays a real file, so git stays clean; all 109 campaigns stay readable.

Then `mkdir -p <worktree>/output/_run_<run_id>/{journal,leases,quarantine,analysis}`
— **after** the shadow pass, so it is not itself symlinked. Add
`!output/_run_*/journal/*.md` to `.gitignore` or the journals are invisible to git.

**Gate zones**, longest resolved prefix wins (`RUN_OUT` is a child of `DATA_RO`,
so it must match first):

| Zone | Read | Write |
|---|---|---|
| worktree | allow | allow |
| `output/_run_<id>/` | allow | allow |
| `models/`, `input/`, `output/` (via shadow) | allow | **card** |
| main repo, incl. `.git` | allow | **card** |
| `~/.claude`, `~/.codex`, `~/.ssh`, `**/private/` | **hard deny** | **hard deny** |

Resolution must use `realpath` on both the leaf **and** the deepest existing
parent — a write creates the leaf, so leaf-only resolution lets
`out_rw/../../../../etc/x` through. Note 33 tracked symlinks already point into
main with absolute targets; realpath catches them, lexical matching does not.

**Verification — and it must fail first.** `output/pn_sia28_analysis/` exists in
main with no tracked files, so the shadow rule symlinks it, and
`code/23_pn_sia28_metrics.py` writes there by default:

```bash
cd <worktree> && conda run -n v2h python code/23_pn_sia28_metrics.py --root <worktree>
# EXPECT: DENIED — realpath resolves into the main checkout
```

Then add `output/pn_sia28_analysis` to the always-real list, re-run the shadow
pass, and re-run. It must print 24 campaigns × (20 BoltzGen + 20 RF2) and assert
960 designs. Finally `diff` the worktree's `per_design.csv` against main's —
byte-identical proves the shadow reads resolve correctly.

---

## Phase 2 — Orchestrator core and UI

New files in `llm-serving/`, stdlib only, `.venv/bin/python` (3.11.8):

| File | Purpose |
|---|---|
| `orchestrator_server.py` | HTTP + SSE fan-out, run registry, process entry point |
| `orchestrator_page.py` | The whole zero-build UI as one inline string |
| `orchestrator_core.py` | Run dict, supervisor/track threads, `WorktreeLock`, `kill_slot` |
| `orchestrator_agents.py` | claude/codex launchers, stream-json parsers |
| `orchestrator_prompts.py` | `build_prompt()` with per-component byte caps — the **only** prompt builder |
| `orchestrator_approvals.py` | Pending-card dict, `request_approval`, classifiers |
| `orchestrator_store.py` | Run dirs, atomic writes, `events.jsonl`, resume |
| `orchestrator_config.py` | Caps, models, timeouts, gate rules |
| `gate-client` (Go, static) | The `PreToolUse` hook binary |

Reuse from `sunroom_server.py`: the run-dict concurrency model, `stop.wait()` as
the universal sleep, drain-inbox-at-top-of-loop, and the compute-then-show-then-
execute-the-same-string gate discipline. Reuse `demo_server.py`'s event
vocabulary (`agent` / `message` / `phase` / `artifact`, per-call accounting).

**Fix these defects rather than inheriting them:** SSE has one consumer and no
replay (give each tab its own queue, add `id:` frames + `Last-Event-ID` + a ring
buffer); the approval wait is not woken by `stop`; one approval channel instead
of N keyed by id; `RUNS` is memory-only (persist to `tmp/orchestrator/runs/<id>/`);
unbounded DOM growth and an attribute-unsafe `esc()` (use `textContent`); the
dead `#dot`/`#st` reference at `sunroom_server.py:549`.

**Commits are the orchestrator's job, not the agents'.** Agents get no git-write
tools at all. After each write task, still under the worktree lock, the
orchestrator commits — giving an exact `base..head` diff for the reviewer,
per-task Undo in the UI, and no chance of an agent bricking the index.

**Two executors, one worktree.** Task-scoped subtree leases, assigned by the
planner at dispatch and enforced by the gate, not by agent good behaviour. A
lease is granted *before* dispatch, so disjointness is the planner's decision
rather than a runtime collision. A crashed agent's lease is **quarantined, never
silently released**: copy dirty files to `quarantine/`, `git restore` the subtree,
surface it to the human. Match on `/proc/<pid>/exe` and compare `starttime`
before signalling anything.

**UI layout:** agent grid (four fixed cards, colour-coded state, never reordered
— position is memory), worktree-lock panel (answers "why is Executor B idle"),
typed message stream with filter chips, approvals pane with live countdowns,
collapsible task ledger with per-task diff/transcript/retry/undo, budget meters,
and a footer carrying the vLLM gauges and the context sparklines. Controls:
pause, resume, stop, per-agent interrupt, note vs redirect, replan, approve/deny.

**Host integration.** Run the orchestrator as a child of
`serve_with_tailscale.py` under `LLM_ORCHESTRATOR=1`, reusing the existing
`--demo` listener on port 7000 — which already sets `FlushInterval = -1` for SSE,
so **no Go rebuild and no DeepSeek token rotation**. The Sun Room and the
orchestrator become mutually exclusive on 7000; assert that at startup.

The supervisor currently tears down the whole stack when *any* child exits, so a
successful run would kill vLLM, OpenCode and DeepSeek. Three layered changes:
the orchestrator never exits (`serve_forever` with no shutdown path); it is
omitted from the watch-loop termination predicate; and it is restarted in the
loop body with a 5 s floor and a 20-restart give-up. `stop(orch)` goes first in
teardown so it checkpoints before Tailscale dies.

---

## Phase 3 — The gate

A `PreToolUse` `command` hook in **exec form** (`args`, no shell — so no tool
input the model controls can become a command injection), configured via
`--settings`, talking to the orchestrator over a **unix socket at mode 0600**.

A unix socket rather than the `http` hook type because a loopback TCP port on a
shared compute node is reachable by every other user on that node, leaving a
token as the only defence. Claude Code applies exactly this check to its own
sockets. `onFailure: "block"` (the default) plus `--permission-prompts none`
means there is no configuration in which a hook failure becomes an allow.

**Blocking semantics — bounded hold, then park.** Hold the hook connection for
up to 300 s. Answer inside that window and the agent continues or stops with a
real reason. Past it, reply with a card-open deny, mark the task `PARKED`, and
leave the card open indefinitely; when the human answers later, re-dispatch the
task fresh with a one-shot pre-approval for that exact argv. This survives agent
idle timeouts, orchestrator restarts and the 6-day job boundary, and it holds no
file descriptors open for hours.

Deny reasons always end with the same sentence — *do not retry and do not work
around it; stop and report* — so the model records a blocker instead of
rewriting the command to slip past the classifier.

**Command triggers:** `sbatch`/`scancel`/`srun`/`salloc`, `git push`/`remote`,
git state changes outside the worktree, `curl`/`wget`/`pip install`/`ssh`,
`rm -r` unless every resolved operand is inside the worktree, redirection
outside, and `python -c`/`bash -c`/`eval` with a non-trivial body. Parse the
shell string properly — split on `;`/`&&`/`||`/pipes, recurse into `$()` — and
**card anything that fails to parse**.

**The revampp-specific one that earns its own line:**
`19_submit_replicates.py` fires **96 jobs**, `19B` 16, `22` 48. The card must
render the job count prominently and show whether `--dry-run` is present. That
single rendering decision is the highest-value thing the gate does here.

**Semantic risk** (the "complete refactoring / redesign / breaking change" the
user asked for) is computed by the orchestrator from git, not by the hook:
AST symbol deltas (removals, signature changes, constant changes), deletion
weight, breadth across directories, edits to spine files, import restructuring,
self-declared `breaking_changes`, and **diff exceeding the review cap**. Red
fires a card directly; amber consults a local `qwen38` classifier that **can only
escalate, never clear** — so its false-negative contribution is zero by
construction and its only cost is extra cards.

Honest limits, which belong in the operator doc: near-perfect on path and
command triggers (the ones that can actually destroy work); ~85–90% recall on
interface-shaped breakage; only ~40–60% on *value*-shaped breakage — a changed
constant, a flipped default, a glob from `*.cif` to `*.pdb`. The reviewer and a
**cumulative run-level gate** (union of changed files and total deletions across
the whole run, against `HEAD` at run start) cover that second class. Target
under ~10 cards per 12-hour run; a gate nobody reads is worse than no gate.

---

## Phase 4 — Drivers

Common to all: `--strict-mcp-config` (**mandatory — see below**),
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, `DISABLE_AUTOUPDATER=1`, per-agent
`CLAUDE_CONFIG_DIR` on node-local `/scratch`, prompt on **stdin** (not argv — a
shared node's `ps` output is public), `--setting-sources ''`.

**`--strict-mcp-config` is the single highest-value flag here**, measured
2026-10-16 on this box. Without it, the turn *after* the first tool call writes
~94,000 tokens of cache creation — regardless of how small the tool result is
(measured against a 14-byte `echo` result). This account's MCP server catalogues
are discovered and injected into every tool-using turn. Measured, same prompt and
tools, `-p --tools Bash`:

| Config | Total input | cache_creation | Cost |
|---|---:|---:|---:|
| baseline | 102,153 | 94,935 | $0.3814 |
| `--strict-mcp-config` | **9,289** | 1,093 | **$0.0061** |

11× the context and **62× the cost**, on a trivial `echo`. Across ~40 executor
tasks that is the difference between ~$15 and ~$0.25 of pure overhead, and
between blowing the context budget and meeting it.

| Agent | Key flags |
|---|---|
| Planner | `--permission-mode plan`, `--tools Read,Glob,Grep,TodoWrite`, `--max-turns 25`, `--max-budget-usd 3` |
| Exec A | `--permission-mode acceptEdits`, `--max-turns 60`, `--max-budget-usd 8`, `Bash(claude:*)`/`Bash(codex:*)` denied |
| Exec B | all five `ANTHROPIC_*_MODEL` vars pinned to `qwen38`, `CLAUDE_CODE_MAX_OUTPUT_TOKENS=12288`, `--max-turns 20` |
| Reviewer | `codex --no-daemon exec -m gpt-6.1-sol`, `CODEX_HOME` on `/scratch`, `--ignore-user-config`, `--ephemeral`, `--sandbox read-only` |

**Reviewer model.** `gpt-6.1-sol` is the current workhorse — the installed
catalogue labels `gpt-6-sol` "previous generation" and `gpt-6.1-sol` "latest
workhorse model for coding and everyday work". **There is no `gpt-6-terra`:**
Terra exists only as `gpt-5.6-terra`, "older balanced model", so it belongs at
the bottom of the chain or not in it. Reviewer chain, in order:
`gpt-6.1-sol` → `gpt-6-sol` → `gpt-6-luna` → (claude sonnet, read-only mode).
`gpt-6-astra` is the frontier option if review quality proves the bottleneck,
but it runs on every task in a 12-hour run, so start at the workhorse tier and
escalate on evidence. Changing this is one line of `routing.yaml`.

`acceptEdits` rather than `bypassPermissions`: the latter short-circuits the
permission system and loses the deny-rule backstop *silently*, while the hook
still runs. `acceptEdits` gives free rein on edits while leaving the hook's
`deny` authoritative — exactly "free rein inside, card outside".

**Exec B specifics.** Pin every `ANTHROPIC_*_MODEL` variable, not just the main
one — Claude Code uses a small model internally for titles and classification,
and an unpinned one asks vLLM for a Haiku model it does not serve, 404ing
mid-session. Thinking is unconditional on this route and bills against
`max_tokens`, so a default output cap produces silent truncations that look like
"Qwen is bad at this task"; 12288 gives ~4k reasoning plus ~8k answer. Keep the
charter file byte-identical so prefix caching hits.

**Reviewer: `--no-daemon` is the critical flag.** The VS Code ChatGPT
extension's codex (pid 407175) currently owns `~/.codex/app-server-daemon/
daemon.lock` and `ipc/ipc.sock`. `--no-daemon` plus a relocated `CODEX_HOME` on
`/scratch` means we never contend — no need to kill anything. There are already
three generations of SQLite-on-NFS corruption backups on disk; do not add a
fourth. Pin the binary by absolute path (there are two different versions on the
box) and `--ignore-user-config`, since the real config marks revampp `trusted`
and sets `workspace-write`.

**Availability vs refusal — two separate paths.** Availability failures
(`api_error`, `api_retry` exhausted, connection refused, budget stop, context
overflow) are observed on the **transport** and fall back automatically down a
per-role chain. A model *declining on judgement* is observed in the **content**
(`model_refusal_no_fallback`, or our own `status: "declined"` schema field) and
**raises a decision card** — the orchestrator never silently re-routes it to
another model. Note Claude Code's own default is wrong for us here:
`--fallback-model` silently retries a refused request elsewhere, so roles whose
refusals matter either get no fallback chain or get the result marked
`REFUSAL_REROUTED` so the human knows a different model did the work.

**Concurrency against vLLM's `--max-num-seqs 8`:** a 6-permit semaphore, 1
reserved for Exec B (never queued behind a classifier) plus 5 shared, leaving 2
permits of headroom for the Sun Room and prefix-cache warmup. Graph captures are
`[1,2,4,8]`, so hold the pool at 1, 2, 4 or 6.

---

## Context budget — the flat-line requirement

Three things would otherwise blow it up, and all three are fixed structurally:

| Source | Cost | Fix |
|---|---|---|
| revampp `PROJECT_GUIDE.md` auto-loaded as `CLAUDE.md` | 70,474 bytes ≈ **17.6k tokens every invocation** | `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`; `-c project_doc_max_bytes=0` for codex; replace with a ~900-token distilled charter |
| Default system prompt + all tool schemas | ~11–14k tokens | `--system-prompt-file` + a short `--tools` list (removes schemas, not just permissions) |
| Resumed sessions | unbounded | fresh process per task |
| **MCP catalogue injection on the first tool call** | **+94k tokens, +$0.37 per task** | **`--strict-mcp-config`** |

**Measured floors on this box, 2026-10-16** (`-p`, sonnet, `--setting-sources ''`,
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, unique prompts to defeat the cache):

| Condition | Total input |
|---|---:|
| `--tools Read,Glob,Grep`, no tool call | 5,455 |
| `--tools Read,Write,Edit,Glob,Grep,Bash`, no tool call | 7,435 |
| `--tools Bash`, tool actually called, **no** `--strict-mcp-config` | 102,153 |
| `--tools Bash`, tool actually called, `--strict-mcp-config` | **9,289** |

So the executor floor is ~7.4k declared and ~9.3k once a tool is genuinely used —
close to the ≈7.35k estimate, but **only with `--strict-mcp-config`**. Note the
estimate was validated against the wrong thing at first: a prompt that never
invokes a tool costs a fifth of one that does. **The startup floor assertion must
exercise a real tool call**, or it will certify a budget that does not hold.

**Per-invocation composition**, all capped, none a function of elapsed time:
planner ≈4.5k (charter, 4 tool schemas, objective, repo map, last 8 task
outcomes, open cards); executors ≈4.75k floor / ≈7.35k with a prior diff capped
at 200 lines; reviewer 1.25k plus a diff hard-capped at **1,500 lines**.

`orchestrator_prompts.py` imports nothing from `orchestrator_core` — that import
boundary is the mechanical guarantee that transcript history cannot leak into a
prompt. It raises `PromptTooLarge` rather than silently sending a bloated one.

**The planner re-plans from a ledger, not history** — one line per task, with
tasks beyond the last 200 collapsing into a roll-up. Task 300 costs what task 3
did.

**Returns are schema-bound** (`--json-schema` / `--output-schema`), with
`maxItems` and `maxLength` throughout and `additionalProperties: false`. A full
executor result is ≤900 tokens whatever happened. The full transcript is
persisted for the UI and **never re-read into any prompt**.

**A diff over the review cap is not truncated — it is refused**, and that refusal
fires the semantic gate with "this is itself the refactor signal". The cap and
the risk detector are the same mechanism.

**Compaction is a failure signal.** `autoCompactEnabled: false`, a `PreCompact`
hook that halts the turn and emits `task_overscoped`, and `compact_boundary` in
the stream as the last-resort detector. On overscope: never resume — re-invoke
the planner to split the task, and record it against the planner's scoping
quality.

**Measured, not estimated:** assert each role's floor with a trivial one-turn
invocation at startup and fail the run loudly if it regresses — that is how a
re-enabled CLAUDE.md gets caught. Plot per-task `input_tokens` against
wall-clock. **A flat line is the acceptance criterion.**

---

## Documentation and memory merge protocol

One principle: **no shared file is ever edited by more than one agent.** Every
hotspot becomes an append-only per-agent stream, reconciled by a single writer.

- Each agent appends to `output/_run_<id>/journal/<agent>.md`; nobody opens
  `documentation/<today>.md` during the run. The planner merges journals in
  timestamp order into `## Session N` sections — which is already revampp's
  same-day convention.
- `project_memory/<topic>.md` ownership is part of the task lease. New knowledge
  goes in a **new file** by default; editing an existing record requires the
  planner to grant it, which forces serialisation.
- `MEMORY.md` gets one JSONL line per record from each agent; the planner folds
  them in. Single-line `O_APPEND` writes under `PIPE_BUF` cannot interleave.
- `documentation/INDEX.md` and `PROJECT_GUIDE.md`'s Current Status are
  **planner-only and final-reconciliation-only**, applied as whole named blocks,
  never line-interleaved. Backfilling INDEX's 22 missing rows is pre-existing
  debt and gets its own approved diff.
- Raw journals are committed alongside the reconciled files, so even a wrong
  reconciliation is recoverable from git. High-water marks in `state.json` make
  reconciliation idempotent and resumable.

Finding worth recording: `.gitattributes`' `CLAUDE.md merge=ours` has **never
worked** — `merge.ours.driver` is unset, so it falls back to the default text
merge. (`union` is built in and needs no config, if a safety net is wanted later.)

---

## Slurm topology and recovery

| Job | What | Lifetime |
|---|---|---|
| Harness | `cpu_long.sh`, htc, 16 CPU / 64 GB | 6 days |
| Orchestrator | child of `serve_with_tailscale.py` | with the harness |
| GPU | `serve_rtx_tunnel.sbatch --time=12:00:00 --partition=rtx6k` | 12 h |

`qos=short`'s MaxWall is 1 day, so 12 h needs no override. **Submit exactly one**
GPU job — the `LLM_RACE` multi-partition pattern is for short opportunistic
sessions, not an authorised allocation. Record job IDs in
`logs/run-<id>-jobs.json` (tracked by `.gitignore`'s `!/logs/*.json`) at
submission time, not afterwards.

**When the GPU job ends**, Exec B's endpoint vanishes. Health-check
`/v1/models` before each dispatch; on failure mark Exec B unavailable, quarantine
its in-flight lease, and surface the choice — resubmit (a fresh approval) or
reassign to Exec A. **No automatic resubmit**; the project policy forbids retry
loops. Plan around the asymmetry: Qwen gets bounded mechanical work early in the
12-hour window, Opus gets the open-ended work that must continue after hour 12.

**Before the 6-day expiry**, read `EndTime` from `scontrol`; stop dispatching at
T-6h, final reconciliation and commit at T-2h, SIGTERM and flush at T-5min.
`$RUNROOT` lives on `/scratch` and dies with the job, so checkpoint to `/vast`
every 60 s and on every state transition.

Runbook covers: orchestrator death (resume reaps all leases and shows a summary
*before* dispatching), a hung agent (check heartbeat and `starttime`, force the
quarantine path, never `kill -9` then hand the lease on), a bad worktree (assert
zero `' D output/'` lines, check main is untouched, roll back to a checkpoint),
and clean abandonment (`git worktree remove --force` + `git branch -D` — keep the
journals and quarantine as evidence even when discarding the work).

**Never:** `scancel 11957223`, `git clean -xdf` in revampp, `git add -A`
anywhere, symlink a directory containing a tracked file, or submit a second GPU
job to see which starts first.

---

## Build order

**Milestone 1 — the UI on a fake run. No models, no tokens, no cost.**
This is the first thing to look at, and the point at which to tell me the
layout is wrong.

0. Pre-flight 0.1–0.4 (0.5 can wait — nothing here spends a token).
1. `orchestrator_store.py` + `orchestrator_config.py`: run dirs, atomic writes,
   `events.jsonl`, `scan_runs`. Testable with no agents.
2. `orchestrator_server.py` + `orchestrator_page.py`, driven by `fake_run.py`
   emitting every event type on a timer — agent state transitions, inter-agent
   messages, diffs, approval cards, lock contention, budget, metrics, errors.
3. `orchestrator_approvals.py` + `gate-client` against the fake run.

   **Milestone 1 is done when:** two browser tabs show identical transcripts;
   sleeping a laptop and waking it replays cleanly from `Last-Event-ID`; several
   approval cards are open at once and resolve independently; the fail-closed
   timeout fires; Stop releases every blocked waiter instantly; and the feed
   stays bounded after 10,000 synthetic events.

**Milestone 2 — the gate is real.**

4. Policy engine with a table-driven test suite seeded with actual revampp
   commands (`python code/19_submit_replicates.py --submit`, `sbatch …`,
   `rm -rf out_rw/tmp`, `git -C ../revampp checkout .`, a `bash -c` wrapper).
   100% trigger coverage before any agent runs.
5. Worktree + shadow tree (Phase 1), verified by the `code/23` deny-then-allow
   test.

**Milestone 3 — real agents.**

6. Phase 0.5 token. Drivers — one real `claude -p` in a throwaway worktree;
   settle the Phase 0.4 unknowns. Then prompts with byte caps, then core with
   the lock, tracks and cancellation.
7. `serve_with_tailscale.py` + `start_harnesses_cpu.sh` edits; dry run with a
   trivial 3-task objective.
8. The real run, watched.

---

## Verification

- **Worktree:** `code/23` denied, then allowed, then byte-identical `per_design.csv`.
- **Isolation:** after a full run, `git -C revampp status --porcelain | wc -l`
  equals the known exclusion count and `output/` mtimes predate the run.
- **Gate:** every row of the trigger table has a test; `sbatch`, `git push`,
  `rm -rf $HOME`, a write through a shadow symlink, and a `bash -c` wrapper all
  card. A killed orchestrator denies rather than allows.
- **Context:** per-task `input_tokens` flat across the run; `compact: 0`.
- **Cards:** under ~10 per 12 hours.
- **Teardown:** the orchestrator exiting does **not** kill vLLM, OpenCode or DeepSeek.

**Recommended first objective** (low risk, real value, zero new compute): parse
the 480 OpenDDE summary-confidence JSONs already on disk via
`code/16_parse_opendde_results.py` and `16B`, then the trimer clash analysis.
Both arms are complete on disk and the memory record still says "pending parse".
Pure CPU over existing structures, no sbatch, no irreplaceable data at risk.

---

## Open risks

- **Three concurrent Claude Code processes on one subscription** will contend on
  rate limits even with a shared token. Tier-1 `--fallback-model` absorbs some;
  expect `api_retry` frames, and treat sustained 429s as a signal to serialise
  the planner against the executors rather than to raise caps.
- `autoCompactEnabled: false` remains **untested** — proving it needs a context
  large enough to trigger compaction, which Phase 0.4 did not do. The `PreCompact`
  hook is the backstop and does not depend on it. (`CLAUDE_CONFIG_DIR` and the
  hook timeout are now settled — see Phase 0.4 results.)
- The 94k MCP injection was found by accident while chasing a 20× discrepancy.
  **Assume there are more flags like it** and keep the per-role floor assertion
  as a permanent startup gate, not a one-off check.
- Qwen has never been measured above concurrency 1 in this project.
- Semantic risk detection is weak on value-shaped breakage; the cumulative
  run-level gate is the mitigation, not the per-diff heuristics.
