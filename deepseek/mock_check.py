#!/usr/bin/env python3
"""Validate the real harness adapter with a local mock model, without GPUs."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from deepseek_server import environment, NODE, CLI
os.umask(0o077)
requests=[]
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        requests.append((self.path,body))
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
        for delta,finish in [({'role':'assistant','content':'CPU adapter check passed.'},None),({},'stop')]:
            event={'id':'mock-only','object':'chat.completion.chunk','created':1,'model':'qwen38','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
            self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
        self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
home=ROOT/'deepseek/mock-home';home.mkdir(mode=0o700,exist_ok=True)
(home/'settings.yaml').write_text((ROOT/'deepseek/home/settings.yaml').read_text().replace('127.0.0.1:8000',f'127.0.0.1:{server.server_port}'))
(home/'AGENTS.md').write_text((ROOT/'deepseek/home/AGENTS.md').read_text())
result={'gpu_used':False,'real_model_used':False,'status':'starting'}
p=None
try:
    with (ROOT/'deepseek/logs/mock-check.log').open('w') as log:
        p=subprocess.Popen([str(NODE),str(CLI),'--profile','headless','Reply with a brief acknowledgement. Do not use any tools.'],cwd=ROOT,env=environment(home),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        p.wait(timeout=90)
    assert p.returncode==0, 'Harness failed; inspect private mock log'
    assert requests, 'No model request received'
    path,body=requests[0]
    result['observed_request']={'path':path,'model':body.get('model'),'keys':list(body),'chat_template_kwargs':body.get('chat_template_kwargs'),'max_tokens':body.get('max_tokens')}
    assert path=='/v1/chat/completions' and body['model']=='qwen38', 'Wrong model route'
    assert body.get('chat_template_kwargs',{}).get('enable_thinking') is False, 'Thinking override missing'
    assert 'max_tokens' in body, 'Output limit missing'
    text=json.dumps(body.get('messages',[]))
    assert 'Exact supporting excerpt' in text, 'Global citation instruction missing from model input'
    result.update(status='passed',requests=len(requests),request_path=path,model=body['model'],thinking_disabled=True,citation_policy_in_model_input=True,tool_schema_count=len(body.get('tools',[])),output_limit=body['max_tokens'])
except Exception as exc: result.update(status='failed',error=f'{type(exc).__name__}: {exc}')
finally:
    if p and p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=5)
    server.shutdown();server.server_close()
    (ROOT/'deepseek/mock-check-results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
sys.exit(0 if result['status']=='passed' else 1)
