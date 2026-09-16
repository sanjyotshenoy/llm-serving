# Authenticated OpenCode browser interface

User requested an OpenCode server link, username and password on 2026-09-14.
Installed official OpenCode 1.18.30 baseline Linux binary with release SHA256
verification. Username is opencode; generated password lives only in
opencode/private/credentials.json and was delivered to the user. Never copy it
into documentation or version control.

Browser URL: http://pitt-qwen-svs64.tail079ecc.ts.net while job is running.
Launch: serve_opencode_rtx.sbatch (two RTX6Ks, 32 CPUs, 256 GiB RAM, ten minutes).
Supervisor uses LLM_OPENCODE=1 to start opencode_server.py along with vLLM and
an optional authenticated tsnet listener on port 80. API listener remains 8000.
Both the outer web proxy and OpenCode enforce HTTP Basic authentication;
Tailscale encrypts transport. Unknown TCP/UDP ports are not forwarded.

OpenCode runs in llm-serving on the GPU node. Its XDG state/config/data/cache are
isolated under opencode/. Local-only provider htc-qwen/qwen38 points at
127.0.0.1:8000/v1; --pure, no autoupdate/sharing/snapshots. Heavy directories are
excluded from file watching. The original example config is kept separately.

CPU preflight passed unauthenticated 401 and authenticated health/config/provider
and browser HTML checks; only htc-qwen provider was returned. Go proxy tests
passed wrong/missing credential rejection and existing routing/streaming checks.
First preflight was interrupted by a too-short per-request startup timeout;
readiness polling was fixed before retrying, with no GPU use.

Previous API-only job 3943685 ended after 9m32s, using 19.067 GPU-minutes.
Its FAILED status resulted from the supervisor treating normal proxy timeout
as failure; fixed before the next launch. Its model served successfully.
After confirming the queue was empty, launched requested combined job 3943813
on gpu-n77 at 12:26:45 Eastern, ten-minute hard limit. Proxy lifetime is 570s,
so endpoint stops around 12:36:16 Eastern (hard job end 12:36:45). OpenCode and
Tailscale started; one OpenCode-to-Qwen prompt check is pending model readiness.
Do not assume these short-lived services remain online in later sessions.

See [OPENCODE.md](../OPENCODE.md) for user instructions. No revampp files changed.

Combined serving validation passed at 12:29:24 Eastern: authenticated
OpenCode 1.18.30 health was healthy, configured model htc-qwen/qwen38, and
one prompt through the OpenCode API returned "OpenCode is ready." without
error. Evidence: logs/opencode-3943813-validation.json. This tests the actual
OpenCode-to-Qwen integration, not only the raw vLLM API. Browser HTML and
authentication passed CPU checks; no coding tools were invoked. The running
session is left available to the user until its original automatic stop.

At user request, changed the Tailscale-facing OpenCode port from 4096 to
80. OpenCode itself stays on 127.0.0.1:4096. Browser URL is now
http://pitt-qwen-svs64.tail079ecc.ts.net (no port suffix). Existing credentials
are unchanged. Rebuilt and passed proxy tests, then verified authenticated
tsnet port-80 listener startup as an ordinary user on CPU and stopped that
test process. No GPU job was submitted. The prior GPU session had already
ended; the new URL becomes available on the next serving launch. Evidence:
opencode/port80-validation.json.

User requested a new test session after the port-80 change. Confirmed an
empty GPU queue and an available Tailscale identity, then submitted job
3943957 (two RTX6Ks, 32 CPUs, 256 GiB RAM, ten-minute hard limit). Started
on gpu-n77 at 12:42:16 Eastern on 2026-09-14; hard stop 12:52:16 Eastern.
OpenCode URL is http://pitt-qwen-svs64.tail079ecc.ts.net with existing
credentials. A CPU-only step in the same allocation is waiting to verify one
short OpenCode-to-Qwen message. Startup validation pending at this entry.

Port-80 test session 3943957 passed at 12:44:59 Eastern: OpenCode healthy,
model htc-qwen/qwen38, and a prompt through its authenticated API returned
"OpenCode is ready." without error. Evidence:
logs/opencode-3943957-validation.json. Session intentionally remains running
for the user, with automatic stop around 12:52 Eastern under the original
ten-minute allocation limit. Use the existing username/password and port-80
URL. Recheck Slurm rather than assuming this temporary session stays online.

User requested reverting the browser endpoint from Tailscale port 80 to
4096. Updated the authenticated web listener and current user instructions.
Local OpenCode stays on 127.0.0.1:4096; credentials are unchanged. The change
applies to the next proxy launch. No GPU job was started for this port edit.

User requested another quick session after reverting to port 4096. Checked
empty queue and available identity, then launched 3944057 on gpu-n80 at
12:56:17 Eastern on 2026-09-14. Two RTX6Ks, 32 CPUs, 256 GiB RAM, ten-minute
hard limit (ends 13:06:17 Eastern). Endpoint:
http://pitt-qwen-svs64.tail079ecc.ts.net:4096; credentials unchanged.
One CPU-only in-allocation OpenCode-to-Qwen readiness check is pending.
Previous tests confirmed COMPLETED by sacct: 3943813 elapsed 571 seconds
(19.033 GPU-minutes); 3943957 elapsed 572 seconds (19.067 GPU-minutes).

Session 3944057 passed its authenticated OpenCode-to-Qwen check at
13:00:41 Eastern on 2026-09-14, returning "OpenCode is ready." without error.
Port-4096 browser endpoint is available with existing credentials. Session
is left running for user testing, with automatic proxy shutdown around
13:05:48 and hard Slurm stop 13:06:17 Eastern. Evidence:
logs/opencode-3944057-validation.json. Recheck Slurm for current availability.

## Anthropic/Claude provider (2026-09-15, API-key only — no OAuth in this build)

Added `"anthropic"` to `enabled_providers` in `opencode/opencode.json`
alongside `"htc-qwen"`, so Claude is selectable without a custom `provider`
block. `opencode/preflight.py` still passes with the new provider enabled.

**Correction, same day, after actually testing the sign-in:** the installed
OpenCode 1.18.30 binary's i18n strings include
`provider.connect.title.anthropicProMax` = "Sign in with Claude Pro/Max",
which looked like native subscription OAuth. A brief no-TTY probe of
`opencode auth login -p anthropic` landing on the API-key prompt was
ambiguous at the time (could have been a missing-TTY artifact). Tested for
real via `tmux` (a genuine pty) three ways: `auth login -p anthropic` (with
and without `-m 'Claude Pro/Max'`), `auth login` with interactive provider
selection (searching "claude": no matches; searching "anthropic": exactly
one entry, "Anthropic", which still goes straight to the API-key prompt),
and the bare TUI's "Connect a provider" dialog (`ctrl+x m` → `ctrl+a` →
only "Anthropic (API key)" listed under Popular; searching "claude" inside
that dialog: "No results found"). All three surfaces agree — this build
exposes Anthropic as **API-key only**; the bundled OAuth string is not wired
to any reachable flow here. `/config/providers` and `opencode models` still
list only `htc-qwen` until a real key is added — an unauthenticated provider
isn't surfaced as a usable model source, not a config bug. To connect Claude
here, supply an Anthropic Console API key at that same prompt (a different
credential from the Claude Pro/Max subscription grant DSH's `anthropic`
route now uses — see [DeepSeek Harness](deepseek_harness.md)). No GPU
allocation needed for sign-in either way. Local `htc-qwen` stays the default
model; OpenCode's `anthropic` route remains configured but unauthenticated.
