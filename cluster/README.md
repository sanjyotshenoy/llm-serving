# Cluster job launchers

These are copies of the Slurm launchers that live in `~/vsc_setup/` on Pitt CRC.
They start the persistent CPU job that hosts the harnesses, outside this
directory's normal entry points. They are kept here so the repository records
how the whole stack is started.

| File | What it does |
|---|---|
| `cpu_long.sh` | The persistent harness job: 4 CPU / 16 GB, 6 days on htc. It starts a tmux session with `claude remote-control` and `codex remote-control` in `PROJECT_DIR`, plus `start_harnesses_cpu.sh` (OpenCode, DeepSeek, Tailscale) from this repo and an sshd that GPU jobs reverse-tunnel vLLM through. |
| `cpu_long_demo.sh` | Run directly, not via sbatch. Submits `cpu_long.sh` at 16 CPU / 64 GB with `LLM_DEMO=1`, for the Sun Room demo (port 7000) or the multi-agent orchestrator. |
| `cpu.sh` | The short (6 h, 2 CPU) interactive tunnel job used by the laptop's SSH config. Not part of the harness. |

**The live copies in `~/vsc_setup/` are what Slurm actually runs.** After
editing either location, copy the change to the other. Dated `.bak-YYYYMMDD`
backups of the live copies stay in `~/vsc_setup/` and are not mirrored here.

Paths are hard-coded for user `svs64` (`PROJECT_DIR`, `LLM_DIR`,
`~/.ssh/id_rsa`); adjust them before use elsewhere. See [STANDALONE.md](../STANDALONE.md)
for the per-user variant other lab members should use instead.
