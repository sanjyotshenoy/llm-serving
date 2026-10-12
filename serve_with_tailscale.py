#!/usr/bin/env python3
"""Supervise the private Tailscale proxy and the existing vLLM serving script."""
import os
from pathlib import Path
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parent


def stop(process):
    if process is None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def main():
    if not os.environ.get('SLURM_JOB_ID'):
        raise SystemExit('Run this through serve_tailscale_rtx.sbatch.')
    if not (ROOT/'tailscale/private/node/tailscaled.state').is_file():
        raise SystemExit('Authenticate on CPU first: ./tailscale_session.sh --mode login')
    os.umask(0o077)
    logpath = ROOT/'tailscale/private'/('proxy-' + os.environ['SLURM_JOB_ID'] + '.log')
    proxy = server = web = deepseek = demo = None
    use_web = os.environ.get("LLM_OPENCODE") == "1"
    use_deepseek = os.environ.get("LLM_DEEPSEEK") == "1"
    # Multi-agent demo UI on Tailscale port 7000; off unless asked for.
    use_demo = os.environ.get("LLM_DEMO") == "1"
    # LLM_VLLM=0 runs the harnesses and proxy only, for the persistent CPU job.
    # A GPU job then reaches these harnesses through an SSH reverse tunnel, so
    # their 127.0.0.1:8000 configuration stays correct without modification.
    use_vllm = os.environ.get("LLM_VLLM", "1") == "1"
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, interrupted)
    try:
        with logpath.open('w') as log:
            # Bounds the whole session: when the proxy exits, the serving job is released.
            duration = os.environ.get('LLM_SESSION_DURATION', '570s')
            proxy_command = [str(ROOT/'tailscale_session.sh'), '--mode', 'proxy', '--duration', duration]
            if use_web:
                web = subprocess.Popen([str(ROOT/'.venv/bin/python'), '-u', str(ROOT/'opencode_server.py')], cwd=ROOT, start_new_session=True)
                proxy_command += ['--web-credentials', str(ROOT/'opencode/private/credentials.json')]
            if use_deepseek:
                dslog = ROOT/'deepseek/logs'/('server-' + os.environ['SLURM_JOB_ID'] + '.log')
                with dslog.open('w') as output:
                    deepseek = subprocess.Popen([str(ROOT/'.venv/bin/python'), '-u', str(ROOT/'deepseek_server.py')],
                        cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
                proxy_command += ['--deepseek']
                print('DeepSeek launch details are in its private per-job log.', flush=True)
            if use_demo:
                demolog = ROOT/'logs'/('demo-' + os.environ['SLURM_JOB_ID'] + '.log')
                with demolog.open('w') as output:
                    demo = subprocess.Popen([str(ROOT/'.venv/bin/python'), '-u', str(ROOT/'sunroom_server.py')],
                        cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
                proxy_command += ['--demo']
            proxy = subprocess.Popen(proxy_command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, cwd=ROOT)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if proxy.poll() is not None:
                    raise RuntimeError('Tailscale stopped before readiness; inspect ' + str(logpath))
                content = logpath.read_text()
                if 'Tailscale proxy listener ready' in content:
                    for line in content.splitlines():
                        if line.startswith(('Tailscale authenticated.', 'OpenCode browser URL:', 'DeepSeek browser URL:', 'Demo browser URL:')):
                            print(line, flush=True)
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError('Tailscale not ready in 30 seconds; authenticate on CPU first. Log: ' + str(logpath))
            if use_vllm:
                server = subprocess.Popen(['bash', str(ROOT/'serve_rtx.sbatch')], cwd=ROOT, start_new_session=True)
                print('Tailscale connected; starting vLLM. Wait for API readiness in this job log.', flush=True)
            else:
                print('Harness-only mode: no vLLM here. Start a GPU job with', flush=True)
                print('serve_rtx_tunnel.sbatch, which reverse-tunnels its vLLM to this node.', flush=True)
            print('Session lifetime limit: ' + duration, flush=True)
            while (proxy.poll() is None
                   and (server is None or server.poll() is None)
                   and (web is None or web.poll() is None)
                   and (deepseek is None or deepseek.poll() is None)
                   and (demo is None or demo.poll() is None)):
                time.sleep(0.5)
            if server is not None and server.poll() is not None:
                return server.returncode
            if proxy.poll() == 0:
                print('Tailscale session limit reached; releasing the serving job.', flush=True)
                return 0
            raise RuntimeError('Tailscale or a web harness stopped; releasing the job.')
    finally:
        # Ignore repeated termination while bounded cleanup completes.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        stop(demo)
        stop(deepseek)
        stop(web)
        stop(server)
        stop(proxy)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
