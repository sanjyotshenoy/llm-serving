"""One small authenticated OpenCode-to-Qwen check within the current GPU job."""
from pathlib import Path
import base64, datetime, json, os, time, urllib.request, urllib.error
ROOT = Path(__file__).resolve().parent.parent
credentials = json.loads((ROOT/'opencode/private/credentials.json').read_text())
auth = 'Basic '+base64.b64encode((credentials['username']+':'+credentials['password']).encode()).decode()
base='http://127.0.0.1:4096'
def call(path, payload=None, timeout=30):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(base+path, data=data, headers={'Authorization':auth,'Content-Type':'application/json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)
deadline=time.monotonic()+390
while time.monotonic()<deadline:
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2) as response:
            if response.status==200: break
    except (OSError, TimeoutError): time.sleep(3)
else: raise SystemExit('vLLM readiness deadline exceeded')
try:
    urllib.request.urlopen(base+'/config',timeout=15)
    raise RuntimeError('OpenCode unexpectedly accepts unauthenticated config requests')
except urllib.error.HTTPError as e:
    assert e.code==401
health=call('/global/health')
config=call('/config')
assert config['model']=='htc-qwen/qwen38'
session=call('/session',{'title':'Qwen connection check'})
try:
    message=call('/session/'+session['id']+'/message',{'model':{'providerID':'htc-qwen','modelID':'qwen38'},'parts':[{'type':'text','text':'Reply with exactly: OpenCode is ready. Do not use any tools.'}]},timeout=60)
except Exception:
    try: call('/session/'+session['id']+'/abort',{},timeout=10)
    except Exception: pass
    raise
text=''.join(part.get('text','') for part in message.get('parts',[]) if part.get('type')=='text')
record={'job_id':os.environ.get('SLURM_JOB_ID'),'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'verification_path':'authenticated OpenCode API on allocated node -> Qwen loopback API','health':health,'model':config['model'],'session_id':session['id'],'response':text,'error':message.get('info',{}).get('error')}
path=ROOT/'logs'/('opencode-'+str(record['job_id'])+'-validation.json')
path.write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record,indent=2),flush=True)
assert text.strip()=='OpenCode is ready.' and record['error'] is None,'OpenCode model check did not return expected text'
