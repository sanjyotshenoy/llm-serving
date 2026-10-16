---
name: lab-meeting-deck
description: The lab-meeting slide deck on LLM agents, MCP and multi-agent orchestration — where it lives, how it is structured, and how to revise it
---

# Lab-meeting deck: LLM Agents, MCP and Multi-Agent Orchestration

**<https://claude.ai/artifact/FnCQRa29X62KoQgukK1o1q>** — 17 slides, 16:9, built
2026-10-12.

**It is not in this repository.** The deck is a Claude Artifact built from the
Slides type, and that artifact is the only copy of its source; the scratchpad it
was written in has been cleared. It is also **private**: it must be shared from
the page's Share menu before anyone else can open it.

Requested as "a schematic of how this works" inside a presentation explaining LLM
agents, MCP and multi-agent orchestration, for an audience of lab members who use
the cluster and know the projects but have mostly used chat interfaces.

## Structure

Five sections, one question each.

| Section | Slides | Question |
|---|---|---|
| s1 | `cover`, `agent-loop`, `tools`, `context` | What an agent is |
| s2 | `nxm`, `mcp`, `protocols` | How agents reach the outside world |
| s3 | `why-multi`, `patterns` | Why several agents, and how |
| s4 | `schematic`, `turn-loop`, `concurrency`, `human` | The Sun Room worked example |
| s5 | `infra`, `numbers`, `limits`, `takeaways` | What we run and what is unproven |

Deck `order`: `cover, agent-loop, tools, context, nxm, mcp, protocols,
why-multi, patterns, schematic, turn-loop, concurrency, human, infra, numbers,
limits, takeaways`. Every slide has `<aside>` speaker notes.

## The claims worth preserving

- An agent is a **loop**, not a model. The model emits a tool *request*; it never
  acts. Everything dangerous stays on our side of that line.
- A tool is a function described in words; the context window is the only memory.
  Those two are the whole design surface.
- **MCP is plumbing** — N×M integrations, the way LSP did it for editors. It makes
  nothing smarter, and tool output is data, never instructions.
- Three honest reasons for multiple agents — context isolation, parallelism,
  different instructions — and one bad one, "more agents, smarter".
- **There is no agent process.** Five agents are five system prompts against one
  vLLM endpoint, coordinating through a shared transcript. This surprises people.
- The **limits** slide is deliberate and must not be cut: the room fixated on
  coffee, blended projects, and burned a workday in under a minute before tuning,
  and several fixes had to be code rather than prompting. With a research
  audience that admission earns the rest of the talk.
- Numbers carry their conditions: concurrency 1, 2,422-token prompts, thinking
  off, nothing measuring long context or coding quality.
- Let agents draft anything; put a human in front of anything irreversible. The
  gated Slack post is the example, and the deck says the production webhook has
  never been fired.

## Look

No design system exists on this account, so the look is the deck's own.

- **Type:** IBM Plex Sans 400/600/700, JetBrains Mono 400/700, both Google Fonts.
  Scale 120 / 72 / 44 / 32 / 24 px on the 1920x1080 canvas.
- **Palette:** `#11161D` ground, `#161D26` and `#1A222C` panels, `#F2F0EA` text,
  `#9AA7B4` muted, `#6B7785` footnotes; accents `#FFB454` amber, `#5AA9E6` blue,
  `#7BD88F` green, `#C792EA` purple, `#FF8C6B` warm red. The limits slide moves
  to a warm dark ground (`#1A1410`) to mark the turn.

## Open

- The cover has **no date and no presenter name**.
- Never rehearsed against a clock; 17 slides is roughly 20–25 minutes without the
  live demo.
- Not shared with anyone yet.

## Revising it

The content is the artifact's own files, not a page:

1. `read` the artifact (returns the Slides type instructions), then `read`
   `project/deck.json` for the slide ids.
2. `read` each `project/slides/<id>.html` to be changed.
3. Save the changed copies under one folder at their `project/...` paths, then
   publish with `url` = the artifact link, `root` = that folder, and the rest in
   `files`.
4. Send `project/deck.json` only when retitling, reordering, adding or removing
   slides, or changing sections or typefaces.

Pairs with [the Sun Room demo](sunroom_demo.md), which is what section s4
describes and what should be run live alongside the talk.
