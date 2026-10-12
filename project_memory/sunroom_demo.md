---
name: sunroom-demo
description: The Sun Room multi-agent demo — what it is, how a turn works, the tuning that mattered, and the gated Slack action
---

# The Sun Room demo

A browser demo for showing multi-agent collaboration to an audience, served over
Tailscale on **port 7000** (`http://pitt-qwen-svs64.tail079ecc.ts.net:7000`).
Five agents with distinct personalities hold a steerable group conversation on
the local Qwen instance; the user plays Jishnu and types into the room.

## Files

| File | Role |
|---|---|
| `sunroom_personas.py` | `ROOM`, `PROJECTS`, `PEOPLE`, `EVENTS` — all the content |
| `sunroom_server.py` | stdlib HTTP server on 127.0.0.1:7000, SSE stream, orchestration |
| `demo_server.py` | the earlier generic fan-out/fan-in demo, kept |
| `demo_multiagent.py` | terminal version, takes `--base` so it runs from a laptop |
| `private/slack.env` | webhook and mention IDs — **git-ignored, mode 600** |

Exposed by the Tailscale proxy's `--demo` flag (added to
`tailscale/proxy/main.go`), started by `LLM_DEMO=1` in `start_harnesses_cpu.sh`
via `serve_with_tailscale.py`. It therefore starts and stops with the harness
stack, and **any change needs a harness restart**, which rotates the DeepSeek
token.

## How a turn works

A **director** model call picks who speaks next from the people currently in the
room — one name, two (concurrent on one vLLM), or WAIT. Each speaker then
generates one short turn from its persona plus room facts, project context and
the recent transcript; `[silent]` means it declines. A sampler reads vLLM's
`/metrics` twice a second so the sidebar shows measured concurrency.

## Tuning that mattered — and why

These were all found by watching it behave badly:

- **The clock burned the day in under a minute.** It advanced 8–18 simulated
  minutes per turn, so a run ended before the user's own messages arrived. Now
  ~5 min/turn, with the morning compressed until everyone has arrived.
- **A director WAIT verdict locked the room up.** Only a direct question from the
  user should hold it: answer two turns, then wait, nudging without resuming, and
  release after two ignored nudges.
- **Prompting alone did not keep it on the work.** A mechanical check scans the
  last two turns for project vocabulary and tells the next speaker to steer back.
- **Agents blended projects.** Fixed by an ownership table *plus* a per-speaker
  reminder of which projects are theirs — the shared table alone reads as
  background, not as a constraint on the speaker.
- **Events fired for absent people.** They are now
  `(text, who_must_be_present)` tuples filtered against who is in the room.
- **A room-level rule is weaker than a per-persona one.** "Only Sanjyot uses
  GPUs" in `ROOM` still had four people discussing GPUs; adding the line to each
  persona fixed it.

## The Slack action is gated

The ending posts to a real channel and pings a real person, so the UI shows a
confirmation card with Send / Don't send. Nothing sends without a click; ten
minutes of silence counts as a decline. This makes rehearsal safe — run the arc
as often as you like and decline.

The card shows `@Jishnu Das`; the posted payload uses the member ID, because a
raw `<@U…>` means nothing on a projector and a bare handle pings nobody.

**The production webhook is installed but has never been fired.** A test
integration was verified end to end.

Related: [[llm-serving-split-architecture]]
