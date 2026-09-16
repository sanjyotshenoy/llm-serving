#!/usr/bin/env python3
"""CPU-only DeepSeek web/auth check; never starts an LLM or a GPU job."""
import http.cookiejar
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from deepseek_server import environment
os.umask(0o077)
logpath=ROOT/'deepseek/logs/preflight-server.log'
result={'gpu_used':False,'status':'starting'}
proc=None
try:
    with logpath.open('w') as log:
        proc=subprocess.Popen([str(ROOT/'.venv/bin/python'),str(ROOT/'deepseek_server.py')],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            if proc.poll() is not None: raise RuntimeError('Web process exited; inspect private preflight log')
            urls=re.findall(r'dsh web: (http://127\.0\.0\.1:3080/\?token=[^\s]+)',logpath.read_text())
            if urls: break
            time.sleep(1)
        else: raise TimeoutError('No web startup URL in 120 seconds')
        def get(url,opener=None,headers=None):
            request=urllib.request.Request(url,headers=headers or {})
            try:
                with (opener.open(request,timeout=10) if opener else urllib.request.urlopen(request,timeout=10)) as resp:
                    return resp.status,resp.read(),resp.headers
            except urllib.error.HTTPError as exc: return exc.code,exc.read(),exc.headers
        result['unauthenticated_status']=get('http://127.0.0.1:3080/')[0]
        assert result['unauthenticated_status']==401
        result['wrong_token_status']=get('http://127.0.0.1:3080/?token=wrong')[0]
        assert result['wrong_token_status']==401
        jar=http.cookiejar.CookieJar();opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        status,body,headers=get(urls[-1],opener)
        result['authenticated_status']=status
        result['html_bytes']=len(body)
        result['session_cookie_received']=len(jar)>0
        result['frontend_boot_present']=b'__DSH_BOOT__' in body
        assert status==200 and len(jar)>0 and b'__DSH_BOOT__' in body
        # Exercise the exact Host + Origin which the Tailscale proxy preserves.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        direct=urllib.request.build_opener(NoRedirect())
        host='pitt-qwen-svs64.tail079ecc.ts.net:3080'
        status,body,headers=get(urls[-1],direct,{'Host':host})
        assert status==303 and headers.get('Set-Cookie'), 'Tailnet token exchange failed'
        cookie=headers['Set-Cookie'].split(';',1)[0]
        status,body,headers=get('http://127.0.0.1:3080/',direct,{'Host':host,'Cookie':cookie})
        assert status==200 and b'__DSH_BOOT__' in body, 'Tailnet host-bound cookie failed'
        result['tailnet_host_login_status']=status
        result['tailnet_host_cookie_valid']=True
        # A malformed authenticated RPC must get past the browser trust/auth fence.
        req=urllib.request.Request('http://127.0.0.1:3080/api/does-not-exist',data=b'{}',
            headers={'Host':host,'Origin':'http://'+host,'Cookie':cookie,'Content-Type':'application/json'})
        try:
            with direct.open(req,timeout=10) as resp: code=resp.status
        except urllib.error.HTTPError as exc: code=exc.code
        assert code not in (401,403), 'Tailnet API rejected Host/Origin or authentication'
        result['tailnet_api_probe_status']=code
        result['status']='passed'
except Exception as exc:
    result.update(status='failed',error=f'{type(exc).__name__}: {exc}')
finally:
    if proc and proc.poll() is None:
        os.killpg(proc.pid,signal.SIGTERM)
        try: proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
    result['process_stopped']=proc is None or proc.poll() is not None
    (ROOT/'deepseek/preflight-results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
sys.exit(0 if result['status']=='passed' else 1)
