"""CPU-only verification of OpenCode authentication and project configuration."""
import subprocess, urllib.request, urllib.error, json, time, base64, os, signal
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.umask(0o077)
credentials = json.loads((ROOT/'opencode/private/credentials.json').read_text())
auth = 'Basic '+base64.b64encode((credentials['username']+':'+credentials['password']).encode()).decode()
with (ROOT/'opencode/private/cpu-preflight.log').open('w') as log:
    p = subprocess.Popen([str(ROOT/'.venv/bin/python'), str(ROOT/'opencode_server.py')], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        deadline = time.monotonic()+90
        while time.monotonic() < deadline:
            if p.poll() is not None: raise RuntimeError('OpenCode exited; inspect private preflight log')
            try:
                urllib.request.urlopen('http://127.0.0.1:4096/config', timeout=3)
                raise RuntimeError('Unauthenticated config request unexpectedly succeeded')
            except urllib.error.HTTPError as e:
                if e.code == 401: break
                raise
            except (OSError, TimeoutError): time.sleep(.5)
        else: raise RuntimeError('OpenCode did not start within 90 seconds')
        print('Unauthenticated request correctly rejected (401).', flush=True)
        results = {}
        for endpoint in ['/global/health', '/config', '/config/providers', '/']:
            request = urllib.request.Request('http://127.0.0.1:4096'+endpoint, headers={'Authorization':auth})
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read()
                results[endpoint] = {'status':response.status, 'bytes':len(data), 'content_type':response.headers.get('Content-Type')}
                if endpoint == '/config':
                    config=json.loads(data)
                    assert config['model']=='htc-qwen/qwen38'
                    print('Default model:', config['model'], flush=True)
                if endpoint == '/config/providers':
                    config=json.loads(data)
                    print('Providers:',[provider['id'] for provider in config['providers']],flush=True)
                if endpoint == '/': assert b'<html' in data.lower(), 'Root did not return browser HTML'
            print(endpoint, results[endpoint], flush=True)
        (ROOT/'opencode/cpu-validation.json').write_text(json.dumps(results,indent=2)+'\n')
    finally:
        try: os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError: pass
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: os.killpg(p.pid,signal.SIGKILL);p.wait()
