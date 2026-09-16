# Workflow and User Preferences

- This is independent of revampp. All deliberate work stays under
  `/vast/djishnu/sanjyot-vast/llm-serving`; do not load the neighboring biological
  project's memory or modify its files for LLM setup.
- The user explicitly emphasized careful GPU use and avoiding long jobs.
  Default to ten-minute hard limits, two GPUs, one allocation at a time, and
  stop promptly when testing finishes. Do not silently scale resources up.
- Download weights without GPUs, using a resumable background task or CPU job.
  Finish preparation and CPU checks before reserving GPU resources.
- Pursue working inference and actual output tokens/s, not only a setup plan.
  Investigate evidence and make bounded retries when necessary; no blind loops.
- GPU queue dry-run estimates proved pessimistic during initial setup. A short
  real job backfilled promptly. Do not promise estimated start times.
- Keep previous authorization and preferences across turns; do not repeatedly
  ask permission for already-authorized routine work.
- Record exact job IDs, outcomes, hardware, settings, and actual GPU time.
  Confirm release rather than assuming server shutdown alone releases a job.
- Keep shared project knowledge in PROJECT_GUIDE.md, project_memory/, and
  documentation/; private agent memory is not the authoritative handoff.
- No GPU runs are needed for documentation-only changes or syntax checks.
