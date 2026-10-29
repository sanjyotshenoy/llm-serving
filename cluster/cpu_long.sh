#!/bin/bash
#SBATCH --output="tunnel_cpu_long.log"
#SBATCH --job-name="llm_remote_control"
#SBATCH --cpus-per-task 4   ### harness alone averages ~0.02 cores, peaks ~3 GB
#SBATCH --mem=16G           ### for the Sun Room demo / orchestrator use cpu_long_demo.sh
#SBATCH --clusters=htc
#SBATCH --partition=htc
#SBATCH --qos=htc-htc-l
#SBATCH --time 6-00:00:00  ### 6 day session

module load anaconda3/2025.7.0-2-python_3.11 # load the modules
module load r/4.4.0

# find open port
PORT=$(python -c 'import socket; s=socket.socket(); s.bind(("", 0));
print(s.getsockname()[1]); s.close()')
scontrol update JobId="$SLURM_JOB_ID" Comment="$PORT"

# Auto-start a detached tmux session with two windows in the project dir:
#   - "claude": `claude remote-control` -- a persistent server reachable from
#     claude.ai/code or the Claude mobile app over outbound HTTPS only (no
#     inbound port needed, so this works even though compute nodes aren't
#     internet-routable). Named after this job so it's identifiable if you
#     have more than one tunnel job running at once. Runs in the foreground,
#     so the pane stays occupied by it. Started with --permission-mode auto:
#     the mobile/web Remote Control UI can only select Manual/Accept edits/
#     Plan (confirmed in official docs, code.claude.com/docs/en/remote-control
#     + permission-modes) -- Auto and Bypass permissions aren't selectable
#     from the app, but the app reflects whatever mode the local session was
#     launched in. Auto still gates real danger (force push, curl|bash, mass
#     deletion, prod deploys, etc.) via a classifier model -- it's not the
#     same as bypassPermissions, which auto-approves literally everything.
#   - "codex": `codex remote-control start` -- starts Codex's own app-server
#     daemon with remote control enabled (pairing via `codex remote-control
#     pair` from this pane once it's up). Unlike claude's, this command
#     daemonizes and returns immediately, so the pane drops back to a login
#     shell right away by design -- the actual server keeps running detached
#     from the pane. NOTE: ~/.codex/state_*.sqlite is on NFS home and only
#     one node can hold its lock at a time -- if another tunnel_cpu_long job
#     is already running elsewhere, this start will fail with a locking or
#     "connection is errored" message. Only run one tunnel job at a time, or
#     `scancel` the stale one first (see tunnel_cpu_long.log / squeue).
# tmux keeps both alive across SSH disconnects; if either process exits, its
# pane drops back to a login shell rather than closing (window command is a
# shell, not the program itself), so you can just retype the command.
PROJECT_DIR=/vast/djishnu/sanjyot-vast/revampp
SESSION=work
tmux new-session -d -s "$SESSION" -n claude -c "$PROJECT_DIR"
tmux send-keys -t "$SESSION:claude" "claude remote-control --name htc-${SLURM_JOB_ID} --spawn=same-dir --permission-mode auto" C-m
tmux new-window -t "$SESSION" -n codex -c "$PROJECT_DIR"
tmux send-keys -t "$SESSION:codex" 'codex-run remote-control start' C-m

# - "harness": the DeepSeek + OpenCode web harnesses and the Tailscale proxy
#   for the llm-serving project, with NO vLLM. They are CPU-only HTTP clients,
#   so keeping them here means they survive across GPU allocations and hand out
#   stable URLs and a stable DeepSeek launch token for the life of this job.
#   When you want local inference, submit serve_rtx_tunnel.sbatch from
#   /vast/djishnu/sanjyot-vast/llm-serving; that GPU job reverse-tunnels its
#   vLLM to 127.0.0.1:8000 on this node, so no harness config has to change and
#   vLLM is never exposed to the cluster network. The launcher refuses to start
#   a second copy on another node, since the Tailscale identity and the harness
#   state directories are single-writer (same class of problem as ~/.codex).
LLM_DIR=/vast/djishnu/sanjyot-vast/llm-serving
tmux new-window -t "$SESSION" -n harness -c "$LLM_DIR"
# LLM_DEMO=1 (set by cpu_long_demo.sh) also starts the Sun Room on port 7000.
tmux send-keys -t "$SESSION:harness" "LLM_DEMO=${LLM_DEMO:-0} $LLM_DIR/start_harnesses_cpu.sh" C-m

# start sshd server on the available port
echo "Starting sshd on port $PORT"
/usr/sbin/sshd -D -p ${PORT} -f /dev/null -h ${HOME}/.ssh/id_rsa
