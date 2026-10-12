#!/usr/bin/env python3
"""Multi-agent collaboration demo UI, served on 127.0.0.1:7000.

A team of agents works a live prompt on the local Qwen instance: a planner
decomposes it, three workers run CONCURRENTLY, a critic reviews, and a writer
produces the artifact. Every inter-agent message is streamed to the browser over
SSE, alongside vLLM's own concurrency metrics so the parallelism is evidenced
rather than asserted.

The Tailscale proxy exposes this on port 7000 when started with --demo.
"""
import json, queue, threading, time, urllib.request, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs

BASE = "http://127.0.0.1:8000"
MODEL = "qwen38"
RUNS = {}
LOCK = threading.Lock()


def chat(system, user, max_tokens=400, timeout=300):
    body = json.dumps({
        "model": MODEL, "max_tokens": max_tokens, "temperature": 0.2,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return (d["choices"][0]["message"]["content"].strip(),
            d.get("usage", {}).get("completion_tokens", 0),
            time.monotonic() - t0)


def metrics():
    try:
        with urllib.request.urlopen(BASE + "/metrics", timeout=4) as r:
            text = r.read().decode()
        run = wait = kv = 0.0
        for line in text.splitlines():
            if line.startswith("vllm:num_requests_running{"): run = float(line.rsplit(" ", 1)[1])
            elif line.startswith("vllm:num_requests_waiting{"): wait = float(line.rsplit(" ", 1)[1])
            elif line.startswith("vllm:kv_cache_usage_perc{"): kv = float(line.rsplit(" ", 1)[1])
        return {"running": run, "waiting": wait, "kv": kv}
    except Exception:
        return None


def emit(run, **ev):
    ev["t"] = round(time.monotonic() - run["t0"], 2)
    run["q"].put(ev)


def sample_loop(run):
    peak = 0
    while not run["stop"].is_set():
        m = metrics()
        if m:
            peak = max(peak, m["running"])
            m["peak"] = peak
            emit(run, type="metrics", **m)
        run["stop"].wait(0.4)


WORKER_ROLES = [
    ("Analyst",  "You analyse the problem's substance. Be specific and concrete."),
    ("Skeptic",  "You find the weaknesses, risks and failure modes. Be concrete, not vague."),
    ("Builder",  "You propose the concrete steps or structure to actually do it."),
]


def orchestrate(run, prompt):
    try:
        emit(run, type="status", text="running")

        # --- Planner: decomposes and addresses each worker directly.
        emit(run, type="agent", name="Planner", state="working")
        plan, toks, secs = chat(
            "You are the Planner of a small agent team: Analyst, Skeptic and Builder. "
            "Split the user's request into exactly three briefs, one per teammate. "
            "Reply as strict JSON: {\"Analyst\":\"...\",\"Skeptic\":\"...\",\"Builder\":\"...\"} "
            "Each brief is one sentence. No other text.",
            prompt, max_tokens=300)
        try:
            briefs = json.loads(plan[plan.index("{"):plan.rindex("}") + 1])
        except Exception:
            briefs = {n: f"{prompt} (focus: {n.lower()})" for n, _ in WORKER_ROLES}
        emit(run, type="agent", name="Planner", state="done", secs=round(secs, 1), tokens=toks)
        for name, _ in WORKER_ROLES:
            emit(run, type="message", frm="Planner", to=name,
                 text=briefs.get(name, prompt))

        # --- Workers: genuinely concurrent on one vLLM instance.
        emit(run, type="phase", text="3 workers running concurrently")
        results = {}

        def work(name, persona):
            emit(run, type="agent", name=name, state="working")
            out, toks, secs = chat(
                f"You are {name} on an agent team. {persona} "
                "Answer in under 90 words. No preamble.",
                f"Team goal: {prompt}\n\nYour brief: {briefs.get(name, prompt)}")
            results[name] = out
            emit(run, type="agent", name=name, state="done", secs=round(secs, 1), tokens=toks)
            emit(run, type="message", frm=name, to="Critic", text=out)
            return name

        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(lambda a: work(*a), WORKER_ROLES))

        # --- Critic: reads everyone, messages the writer.
        emit(run, type="agent", name="Critic", state="working")
        joined = "\n\n".join(f"[{k}]\n{v}" for k, v in results.items())
        crit, toks, secs = chat(
            "You are the Critic. Given three teammates' contributions, state in under 70 words "
            "what is missing, contradictory or weak. Be specific. No praise.",
            f"Team goal: {prompt}\n\n{joined}")
        emit(run, type="agent", name="Critic", state="done", secs=round(secs, 1), tokens=toks)
        emit(run, type="message", frm="Critic", to="Writer", text=crit)

        # --- Writer: produces the artifact.
        emit(run, type="agent", name="Writer", state="working")
        art, toks, secs = chat(
            "You are the Writer. Produce the finished deliverable the team was asked for, "
            "incorporating the contributions and addressing the critique. Use short markdown "
            "with a title and sections. Be substantive, not meta. Do not mention the team.",
            f"Request: {prompt}\n\nContributions:\n{joined}\n\nCritique to address:\n{crit}",
            max_tokens=900)
        emit(run, type="agent", name="Writer", state="done", secs=round(secs, 1), tokens=toks)
        emit(run, type="artifact", text=art)
        emit(run, type="status", text="done")
    except Exception as e:
        emit(run, type="error", text=f"{type(e).__name__}: {e}")
        emit(run, type="status", text="error")
    finally:
        run["stop"].set()
        run["q"].put(None)


PAGE = r"""<!doctype html><html><head><meta charset="utf-8">
<title>Multi-agent demo — local Qwen</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#0d1117;color:#e6edf3;
 font:15px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:14px 20px;border-bottom:1px solid #30363d;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
h1{font-size:17px;margin:0;font-weight:650;letter-spacing:.2px}
.sub{color:#8b949e;font-size:13px}
.wrap{padding:16px 20px;max-width:1500px;margin:0 auto}
.row{display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap}
input{flex:1;min-width:280px;padding:11px 13px;border-radius:8px;border:1px solid #30363d;
 background:#010409;color:#e6edf3;font-size:15px}
button{padding:11px 22px;border-radius:8px;border:0;background:#238636;color:#fff;
 font-size:15px;font-weight:600;cursor:pointer}
button:disabled{background:#30363d;color:#8b949e;cursor:default}
.gauges{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.g{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 14px;min-width:120px}
.g b{display:block;font-size:24px;font-variant-numeric:tabular-nums}
.g span{color:#8b949e;font-size:11px;text-transform:uppercase;letter-spacing:.6px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:1000px){.cols{grid-template-columns:1fr}}
.card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:12px 14px;margin-bottom:10px}
.card h3{margin:0 0 6px;font-size:13px;letter-spacing:.5px;text-transform:uppercase;color:#8b949e}
.agents{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}
.a{background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:9px 11px}
.a .n{font-weight:650}
.a .s{font-size:12px;color:#8b949e}
.a.working{border-color:#d29922;box-shadow:0 0 0 1px #d2992233}
.a.done{border-color:#238636}
.msg{border-left:2px solid #1f6feb;padding:5px 0 5px 10px;margin:8px 0}
.msg .h{font-size:12px;color:#58a6ff;font-weight:600;margin-bottom:2px}
.msg .b{color:#c9d1d9;font-size:13.5px;white-space:pre-wrap}
#art{white-space:pre-wrap;font-size:14.5px}
#msgs{max-height:48vh;overflow:auto}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#8b949e;margin-right:6px}
.dot.on{background:#238636}
</style></head><body>
<header>
  <h1>Multi-agent collaboration</h1>
  <span class="sub">Planner → 3 concurrent workers → Critic → Writer · all on one local vLLM instance (qwen38)</span>
  <span class="sub" style="margin-left:auto"><span class="dot" id="dot"></span><span id="st">idle</span></span>
</header>
<div class="wrap">
  <div class="row">
    <input id="p" placeholder="Give the team something to produce…"
      value="Design a one-week onboarding plan for a new student joining an HPC-based ML lab.">
    <button id="go">Run team</button>
  </div>
  <div class="gauges">
    <div class="g"><span>concurrent in engine</span><b id="run">0</b></div>
    <div class="g"><span>peak concurrent</span><b id="peak">0</b></div>
    <div class="g"><span>queued</span><b id="wait">0</b></div>
    <div class="g"><span>kv cache</span><b id="kv">0%</b></div>
    <div class="g"><span>elapsed</span><b id="el">0.0s</b></div>
  </div>
  <div class="card"><h3>Team</h3><div class="agents" id="ag"></div></div>
  <div class="cols">
    <div class="card"><h3>Messages between agents</h3><div id="msgs"></div></div>
    <div class="card"><h3>Artifact</h3><div id="art" style="color:#8b949e">Nothing yet.</div></div>
  </div>
</div>
<script>
const AG=["Planner","Analyst","Skeptic","Builder","Critic","Writer"];
const el=i=>document.getElementById(i);
function resetAgents(){el('ag').innerHTML='';AG.forEach(n=>{
 const d=document.createElement('div');d.className='a';d.id='a-'+n;
 d.innerHTML='<div class="n">'+n+'</div><div class="s" id="s-'+n+'">waiting</div>';el('ag').appendChild(d);});}
resetAgents();
el('go').onclick=async()=>{
  const prompt=el('p').value.trim(); if(!prompt)return;
  el('go').disabled=true; resetAgents(); el('msgs').innerHTML='';
  el('art').textContent='Nothing yet.'; el('art').style.color='#8b949e';
  ['run','peak','wait'].forEach(i=>el(i).textContent='0'); el('kv').textContent='0%';
  el('dot').className='dot on'; el('st').textContent='starting';
  const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({prompt})}); const {run_id}=await r.json();
  const es=new EventSource('/api/events?run='+run_id);
  es.onmessage=e=>{
    const d=JSON.parse(e.data);
    el('el').textContent=(d.t||0).toFixed(1)+'s';
    if(d.type==='metrics'){el('run').textContent=d.running;el('peak').textContent=d.peak;
      el('wait').textContent=d.waiting;el('kv').textContent=(d.kv*100).toFixed(1)+'%';}
    if(d.type==='agent'){const c=el('a-'+d.name); if(c){c.className='a '+d.state;
      el('s-'+d.name).textContent=d.state==='done'?(d.secs+'s · '+d.tokens+' tok'):'working…';}}
    if(d.type==='phase'){el('st').textContent=d.text;}
    if(d.type==='message'){const m=document.createElement('div');m.className='msg';
      m.innerHTML='<div class="h">'+d.frm+' → '+d.to+'</div><div class="b"></div>';
      m.querySelector('.b').textContent=d.text; el('msgs').appendChild(m);
      el('msgs').scrollTop=el('msgs').scrollHeight;}
    if(d.type==='artifact'){el('art').textContent=d.text;el('art').style.color='#e6edf3';}
    if(d.type==='error'){el('art').textContent=d.text;el('art').style.color='#f85149';}
    if(d.type==='status'&&(d.text==='done'||d.text==='error')){
      el('st').textContent=d.text; el('dot').className='dot'; el('go').disabled=false; es.close();}
  };
  es.onerror=()=>{el('go').disabled=false;el('dot').className='dot';es.close();};
};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/events":
            rid = parse_qs(u.query).get("run", [""])[0]
            with LOCK:
                run = RUNS.get(rid)
            if not run:
                self.send_error(404); return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                ev = run["q"].get()
                if ev is None:
                    break
                try:
                    self.wfile.write(b"data: " + json.dumps(ev).encode() + b"\n\n")
                    self.wfile.flush()
                except Exception:
                    break
            return
        self.send_error(404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            self.send_error(404); return
        n = int(self.headers.get("Content-Length", 0))
        prompt = json.loads(self.rfile.read(n) or b"{}").get("prompt", "").strip()
        rid = uuid.uuid4().hex[:12]
        run = {"q": queue.Queue(), "t0": time.monotonic(), "stop": threading.Event()}
        with LOCK:
            RUNS[rid] = run
        threading.Thread(target=sample_loop, args=(run,), daemon=True).start()
        threading.Thread(target=orchestrate, args=(run, prompt), daemon=True).start()
        body = json.dumps({"run_id": rid}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 7000), Handler)
    print("Multi-agent demo on http://127.0.0.1:7000", flush=True)
    srv.serve_forever()
