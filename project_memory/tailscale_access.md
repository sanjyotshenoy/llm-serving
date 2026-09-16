# Tailscale access

User requested Tailscale setup on 2026-09-14. This is authorized setup work,
separate from revampp. Installation, compilation, login and networking checks
use CPUs only. No new GPU job was submitted.

Implementation: official Tailscale 1.102.4 CLI/archive (SHA256 verified) plus a
small proxy embedding `tailscale.com/tsnet` at that version. Local Go 1.27.1
archive was verified against go.dev's published SHA256. Source/dependency lock
files live in `tailscale/proxy/`; rebuild via `tailscale/build_proxy.sh` with
two CPU threads and project-local caches.

Why tsnet: ordinary userspace tailscaled can forward all localhost ports on a
shared compute host. tsnet's unregistered TCP/UDP flows are rejected; only TCP
8000 is registered. Proxy permits `/v1/` and `/health`, flushes token streaming
immediately, and uses fixed loopback backend 127.0.0.1:8000. Tailnet transport is
encrypted; harness URL is http://TAILNET_HOSTNAME:8000/v1 (model qwen38). This does
not configure public Funnel, subnet routing, exit nodes, system DNS, or SSH.
Access follows the user's tailnet policy, which may allow other tailnet members.

Persistent node identity: `pitt-qwen-svs64`. Credentials are under owner-only
`tailscale/private/node/`. Never print the state file or commit it. All
sessions acquire the same file lock so the identity cannot be active on two
cluster hosts concurrently. Credentials survive shutdown for future short jobs.
Login URL is printed to the user only, not copied into durable documentation.

Commands: `./tailscale_session.sh --mode login` to authenticate; `--mode check
--duration 10m` for a fixed CPU health endpoint; Slurm launch through
`serve_tailscale_rtx.sbatch`. The latter reuses `serve_rtx.sbatch` and its two-RTX6K,
ten-minute configuration, waits up to 30 seconds for Tailscale, and supervises
both process groups. Proxy timeout is 570 seconds. Stop the CPU check before
submitting a serving job. Account approval must happen on CPU first.

Status at setup: binaries installed; browser authentication requested via a
bounded CPU-only check. Authentication and cross-device reachability are pending
until explicitly verified. No GPU-node Tailscale run or full harness test yet;
prior 116.5 tokens/s measurement did not include Tailscale. CRC documentation
does not explicitly address Tailscale; technical connectivity is not a policy
endorsement. Recheck current process/job state, not historical metadata.

Full instructions: [TAILSCALE.md](../TAILSCALE.md).

CPU verification completed: API path restriction and immediate SSE flushing tests
passed; a second session was rejected by the shared identity lock; state/log
permissions and documentation/syntax checks passed. Tailscale netcheck from
htc-n27 confirmed outbound UDP and IPv4, nearest DERP Chicago at 11.8 ms.
Validation summary: tailscale/validation.json. Browser approval was still
pending at this check. The setup health session expires automatically after
15 minutes; use the documented login command to obtain a fresh link if needed.

Account correction: user enrolled the device in the wrong account, then
deleted it and received HTTP 403 from the old login link. Stopped the verified
setup process (TERM did not finish within ten seconds, then KILL), acquired its
state lock, and archived its identity under tailscale/private/node-retired-<UTC>.
Started a fresh bounded 15-minute CPU check. No GPU job. The original tailnet
address is obsolete; correct-account browser approval is pending.

Correct-account sign-in confirmed: 2026-09-14T16:08:38Z. Active identity is
pitt-qwen-svs64.tail079ecc.ts.net (100.88.213.117). The
CPU check listener is ready on TCP 8000 and its process identity was verified.
API base URL: http://pitt-qwen-svs64.tail079ecc.ts.net:8000/v1.
Laptop-to-cluster health check is still pending. The temporary setup check
has a 15-minute lifetime from 16:06:32 UTC. No GPU job was submitted.

User confirmed the laptop CPU health check works (one request also logged).
At their request, stopped the CPU check and confirmed the shared identity lock
was released. Queue was empty before submitting GPU serving job 3943685 on
gpu-n77: two RTX6Ks, ten-minute limit, 2026-09-14 around 12:13 Eastern. Tailscale
reconnected using the same hostname; vLLM startup and a short API probe are in
progress. Serving is intentionally left available to the user until its bounded
job ends. No extra GPU allocation was made for the CPU probe.

Serving job 3943685 verified ready at 12:17:07 Eastern: /v1/models lists
qwen38; one 22-input/7-output-token chat request returned "Local LLM is ready."
Probe ran through loopback HTTP in a CPU-only step of the existing allocation.
Tailscale proxy is connected on gpu-n77 at the same tailnet address; an external
GPU-session request has not yet been independently observed. Two GPUs remain
allocated intentionally for user access, with automatic proxy stop around
12:22:44 Eastern and hard Slurm stop by 12:23:13 on 2026-09-14. Recheck current
state before relying on this temporary availability. Evidence:
logs/serve-tailnet-3943685-validation.json. This was a readiness check, not a
new throughput benchmark; the prior 116.5 decode tokens/s result still applies
only to its documented initial benchmark conditions.
