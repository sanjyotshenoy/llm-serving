# Tailscale access for the LLM

Everything lives in `/vast/djishnu/sanjyot-vast/llm-serving`.
This uses Tailscale's official `tsnet` library, pinned to 1.102.4, embedded in a
small HTTP proxy. It requires no root, TUN device, system service, DNS changes,
subnet routing, or GPU for account setup. The standalone Tailscale CLI binaries
are also installed at `tailscale/current/`, with the official archive checksum
recorded in `tailscale/install-manifest.json`.

For the authenticated OpenCode browser interface on optional Tailscale port 4096, see
[OPENCODE.md](OPENCODE.md). That combined job runs the UI and model together;
the API-only setup below continues to use port 8000.

## Authenticate once on CPU

```bash
cd /vast/djishnu/sanjyot-vast/llm-serving
./tailscale_session.sh --mode login
```

Open the printed Tailscale login link in your browser and choose your tailnet.
The device name is `pitt-qwen-svs64`. This command ends after successful login;
it has a 15-minute limit. Repeat it if login expires. No auth key needs to be
pasted into a script or chat. State is kept under `tailscale/private/node/`
with owner-only permissions. Treat that directory as credentials; do not commit
or copy it to someone else's account.

## Check connectivity without GPUs

On the cluster, inside an existing CPU allocation:

```bash
./tailscale_session.sh --mode check --duration 10m
```

On your laptop, sign into the same tailnet with the Tailscale app. Take the
hostname printed by the cluster command and run:

```bash
curl http://TAILNET_HOSTNAME:8000/health
```

Expected: `{"status":"tailscale-connected","gpu_used":false}`.
The printed Tailscale IP also works if MagicDNS is unavailable. Stop the CPU
check with Ctrl-C before submitting the GPU job: the persistent node identity
is locked to one process at a time, including across cluster hosts.

## Start inference over Tailscale

After authentication and connectivity checking:

```bash
env -u SLURM_MEM_PER_CPU -u SLURM_MEM_PER_GPU sbatch serve_tailscale_rtx.sbatch
squeue -M gpu -u "$USER"
# Read logs/serve-tailnet-JOB_ID.log for the base URL and vLLM startup.
# Release the allocation when finished:
scancel -M gpu JOB_ID
```

This uses the same two-RTX6K configuration and ten-minute hard Slurm limit as
`serve_rtx.sbatch`. `serve_with_tailscale.py` gives Tailscale 30 seconds to become
ready, then launches the original serving script. It stops both process groups
if either exits. Proxy lifetime is capped at 570 seconds, including startup.
Authenticate on CPU first so browser login does not consume a GPU allocation.

Use the printed **`http://TAILNET_HOSTNAME:8000/v1`** as your harness base URL,
with model **`qwen38`**. For OpenCode, replace the `baseURL` in
`opencode.example.json` with this URL. On your laptop, verify real inference
availability with `curl http://TAILNET_HOSTNAME:8000/v1/models` after vLLM is ready.
No existing harness configuration is modified by these scripts.

The URL is HTTP inside Tailscale's encrypted transport. It is accessible only
through the tailnet, according to its access policy, and does not need HTTPS
certificate setup. It is not a public Funnel endpoint. The same persistent node
identity moves to the allocated GPU host; it is offline when no session runs.

## Why an embedded proxy

Ordinary `tailscaled --tun=userspace-networking` can forward incoming traffic
to unrelated localhost ports on a shared compute node. The embedded tsnet
server rejects unregistered TCP/UDP ports. We register only TCP 8000 and proxy
only `/v1/` API paths and `/health` to vLLM at `127.0.0.1:8000`. Streaming responses
are flushed immediately. The CPU check serves a fixed health response and
never connects to vLLM.

Tailscale access follows your tailnet's grants/ACLs; the default may allow other
members of that tailnet to access the API. Keep access limited to the intended
clients. This setup does not configure an exit node, cluster subnet router,
Tailscale SSH, or public sharing.

Pitt CRC's published access instructions document its VPN and SSH paths but do
not explicitly address Tailscale. Technical connectivity does not establish a
CRC policy endorsement. GPU-node networking can differ from the CPU node used
for setup; no GPU allocation is submitted merely to install Tailscale.

## Maintenance and validation

- Source: `tailscale/proxy/main.go`; dependency versions: `go.mod` and `go.sum`.
- Rebuild and run focused CPU tests: `bash tailscale/build_proxy.sh`.
- Local Go compiler: `tailscale/go/`; checksum: `tailscale/go-install-manifest.json`.
- Private per-job proxy logs: `tailscale/private/proxy-JOB_ID.log`.
- `tailscale/private/node/last-session.json` records the last connected address;
  it is historical information, not proof the node is currently online.
- Persistent identity means only one login/check/serving session at once. The
  lock is released on process exit; do not delete the lock file to bypass it.
- Stop sessions with Ctrl-C or the task's `scancel`; do not kill historical PIDs.
- Installation and CPU tests do not validate GPU-node connectivity or a full
  OpenCode session. The existing 116.5 tokens/s benchmark predates Tailscale.

Sources: [Tailscale tsnet](https://tailscale.com/kb/1244/tsnet),
[tsnet implementation](https://github.com/tailscale/tailscale/blob/v1.102.4/tsnet/tsnet.go),
[Official packages](https://pkgs.tailscale.com/stable/),
[CRC access instructions](https://crc.pitt.edu/requesting-new-account/accessing-cluster).
