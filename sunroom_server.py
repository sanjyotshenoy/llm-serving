#!/usr/bin/env python3
"""The Sun Room — a live, steerable multi-agent simulation of one lab office.

Five agents with distinct personalities hold a group conversation on the local
Qwen instance. You are Jishnu, the PI: you type into the room and steer it.
A director model picks who speaks next, so turn-taking is natural — sometimes two
people talk at once (genuinely concurrent on one vLLM), sometimes the room waits
for you, and occasionally someone asks why you have gone quiet.

Served on 127.0.0.1:7000; the Tailscale proxy exposes it with --demo.
Set SLACK_WEBHOOK_URL to let Zarifeh actually post the closing message.
"""
import json, os, queue, random, threading, time, urllib.request, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs
from sunroom_personas import ROOM, PROJECTS, PEOPLE, EVENTS

BASE = os.environ.get("SUNROOM_BASE", "http://127.0.0.1:8000")
MODEL = os.environ.get("SUNROOM_MODEL", "qwen38")
SLACK = os.environ.get("SLACK_WEBHOOK_URL", "").strip()
# A real Slack ping needs the member ID, e.g. "<@U01ABCDEF>". Plain "@Jishnu"
# renders as literal text and notifies nobody.
MENTION = os.environ.get("SLACK_MENTION", "@Jishnu").strip()
# What the UI shows. The posted payload uses MENTION (a member ID) so the ping
# actually resolves; a raw "<@U...>" on screen would mean nothing to an audience.
SHOW_MENTION = os.environ.get("SLACK_SHOW_MENTION", "@Jishnu Das").strip()
SLACK_CHANNEL = os.environ.get("SLACK_CHANNEL", "#jamming-with-jishnu").strip()
# Reading pace. Higher is slower. Adjustable live so a demo can be slowed on stage.
PACE = float(os.environ.get("SUNROOM_PACE", "1.0"))
RUNS, LOCK = {}, threading.Lock()
NAMES = list(PEOPLE)


def chat(system, user, max_tokens=180, temp=0.85, timeout=240):
    body = json.dumps({
        "model": MODEL, "max_tokens": max_tokens, "temperature": temp,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"].strip()


def metrics():
    """Read vLLM's own counters. Cumulative totals are differenced by the sampler."""
    want = {"vllm:num_requests_running{": "running",
            "vllm:num_requests_waiting{": "waiting",
            "vllm:kv_cache_usage_perc{": "kv",
            "vllm:generation_tokens_total{": "gen",
            "vllm:prompt_tokens_total{": "prompt",
            "vllm:prefix_cache_hits_total{": "hits",
            "vllm:prefix_cache_queries_total{": "queries",
            "vllm:num_preemptions_total{": "preempt"}
    try:
        with urllib.request.urlopen(BASE + "/metrics", timeout=4) as r:
            t = r.read().decode()
        out = {v: 0.0 for v in want.values()}
        for line in t.splitlines():
            for pre, key in want.items():
                if line.startswith(pre):
                    out[key] = float(line.rsplit(" ", 1)[1]); break
        return out
    except Exception:
        return None


def emit(run, **ev):
    ev.setdefault("clock", run["clock"])
    run["q"].put(ev)


def beat(run, text=""):
    """Pause before a line lands, scaled to how long it takes to read."""
    pace = run.get("pace", PACE)
    run["stop"].wait(min(0.5 + len(text) / 70.0, 3.6) * pace)


def clock_str(mins):
    h, m = divmod(mins, 60)
    ap = "AM" if h < 12 else "PM"
    hh = h if 1 <= h <= 12 else (h - 12 if h > 12 else 12)
    return f"{hh}:{m:02d} {ap}"


def present(run):
    return [n for n, v in PEOPLE.items() if run["clock"] >= v.get("arrives", 540)]


def check_arrivals(run):
    """Announce people as they get in, so the room fills over the morning."""
    for n in present(run):
        if n not in run["arrived"]:
            run["arrived"].add(n)
            emit(run, type="arrive", who=n)
            if run["clock"] > 9 * 60 + 5:
                late = " (late, as usual)" if n == "Sanjyot" else ""
                emit(run, type="narrator",
                     text=f"{clock_str(run['clock'])} — {n} gets in{late}.")


WORK_WORDS = ("axlotl", "focal", "gifs", "abmr", "spacetravlr", "intpin", "correlates",
              "rule", "compartment", "physicell", "spatial", "omics", "revision",
              "reviewer", "pitt.inc", "manuscript", "figure", "slide", "abstract",
              "preprint", "antibod", "model", "analysis", "data", "retreat")


def drifting(run, n=2):
    """True when the last few turns were banter rather than work."""
    recent = [l for l in run["log"][-n:] if not l.startswith("[")]
    if len(recent) < n:
        return False
    return not any(w in l.lower() for l in recent for w in WORK_WORDS)


def transcript(run, n=14):
    return "\n".join(run["log"][-n:]) or "(the room is quiet)"


def sampler(run):
    """Publish live engine stats: concurrency, throughput and cache behaviour."""
    peak = 0.0
    base = None          # counter values when this run started
    last = None          # (timestamp, generated tokens) for the rate
    rate = 0.0
    while not run["stop"].is_set():
        m = metrics()
        if m:
            now = time.monotonic()
            if base is None:
                base = dict(m)
            if last is not None and now > last[0]:
                inst = (m["gen"] - last[1]) / (now - last[0])
                rate = inst if rate == 0 else rate * 0.6 + inst * 0.4   # smoothed
            last = (now, m["gen"])
            peak = max(peak, m["running"])
            q = m["queries"] - base["queries"]
            emit(run, type="metrics",
                 running=m["running"], waiting=m["waiting"], kv=m["kv"], peak=peak,
                 toks=int(m["gen"] - base["gen"]),
                 prompt=int(m["prompt"] - base["prompt"]),
                 rate=round(rate, 1),
                 hit=round(100.0 * (m["hits"] - base["hits"]) / q, 1) if q > 0 else 0.0,
                 preempt=int(m["preempt"] - base["preempt"]))
        run["stop"].wait(0.5)


def director(run):
    """Choose who speaks next among the people actually in the room."""
    here = present(run)
    if not here:
        return []
    if len(here) == 1:
        return here
    try:
        out = chat(
            "You direct a realistic group conversation in one lab office. Given the "
            "transcript, reply with ONLY who should speak next. Options: a single name, "
            "or two names separated by a comma if two people would plausibly talk over "
            "each other. Only reply WAIT in the rare case that someone has just asked "
            "Jishnu a direct question and nobody else would speak before he answers. "
            "Normally you should pick a name. "
            f"Names: {', '.join(here)}. Do not pick someone who just spoke twice in a row. "
            "Reply with names only, nothing else.",
            f"{ROOM}\n\n{PROJECTS}\n\nTranscript so far:\n{transcript(run)}\n\n"
            "Prefer whoever actually shares the project under discussion.\n"
            "Who speaks next?",
            max_tokens=16, temp=0.6)
        picked = [p.strip() for p in out.replace("\n", ",").split(",")]
        picked = [p for p in picked if p in here][:2]
        if "WAIT" in out.upper() and not picked:
            return []
        return picked or [random.choice(here)]
    except Exception:
        return [random.choice(here)]


def speak(run, name):
    p = PEOPLE[name]
    OWNS = {"Sanjyot": "IntPins, Correlates, and the technical side of Axlotl-kg",
            "Trirupa": "Axlotl-kg (you lead it) and AbMR",
            "Zarifeh": "FOCAL-GIFS, the biological side of Axlotl-kg, and your own "
                       "SpaceTravLR-based project",
            "Swapnil": "FOCAL-GIFS",
            "Palak":   "your SpaceTravLR applications work"}
    extra = ("\nThe projects you actually work on are: " + OWNS.get(name, "") +
             ". Report status only on those. You may ask others about theirs or offer "
             "ideas, but never describe yourself as doing work on a project you are "
             "not on, and never blend two projects' science together.")
    if drifting(run):
        extra += ("\nThe last couple of messages were off-topic banter. Your turn should "
                  "bring the conversation back to one of the projects — ask someone about "
                  "theirs, or report where yours stands.")
    if run["ending"]:
        extra = ("\nJishnu has just left to catch a flight to a conference and will be "
                 "away about a week. The room is now working out "
                 "who is presenting at the next lab meeting. The answer is Akanksha. "
                 "If you are Zarifeh, you are the one who will post it to the lab Slack.")
    try:
        line = chat(
            p["persona"] + "\n\n" + ROOM + "\n\n" + PROJECTS + extra +
            "\n\nTalk about the actual work most of the time — the state of these "
            "projects, what is blocking them, what to try next, what you need from "
            "whoever you are talking to. Ask colleagues about their projects. "
            "Jokes, coffee and cluster grumbling are garnish, not the substance.\n"
            "You are in a group conversation. Speak ONLY as yourself, one short turn: "
            "at most two sentences, like a real message in a group chat. No name prefix, "
            "no stage directions, no quotation marks. If you genuinely would not speak right "
            "now, reply with exactly: [silent]",
            f"Transcript:\n{transcript(run)}\n\nYour turn, {name}:",
            max_tokens=120)
    except Exception as e:
        return None
    line = line.strip().strip('"')
    if line.lower().startswith(f"{name.lower()}:"):
        line = line.split(":", 1)[1].strip()
    if "[silent]" in line.lower() or not line:
        return None
    return line


def post_slack(text):
    if not SLACK:
        return {"sent": False, "reason": "SLACK_WEBHOOK_URL not set — message composed but not posted"}
    try:
        req = urllib.request.Request(SLACK, data=json.dumps({"text": text}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return {"sent": True, "status": r.status}
    except Exception as e:
        return {"sent": False, "reason": f"{type(e).__name__}: {e}"}


def simulate(run):
    try:
        emit(run, type="status", text="running")
        emit(run, type="narrator", text="9:00 AM — the Sun Room fills up.")
        turns = 0
        idle_since = None
        while not run["stop"].is_set() and run["clock"] < 17 * 60:
            # Drain anything Jishnu typed.
            while True:
                try:
                    msg = run["inbox"].get_nowait()
                except queue.Empty:
                    break
                run["log"].append(f"Jishnu (PI): {msg}")
                emit(run, type="say", who="Jishnu", text=msg, pi=True)
                idle_since = None
                run["nudges"] = 0
                run["awaiting"] = False
                # A direct question: let the room answer for a couple of turns,
                # then hold for his reply rather than talking among themselves.
                run["answer_budget"] = 2 if msg.rstrip().endswith("?") else 0
                low = msg.lower()
                if any(k in low for k in ("leaving", "heading out", "got a meeting",
                                          "another meeting", "i'm off", "im off", "bye",
                                          "my uber", "flight to", "catch my flight",
                                          "see you guys next week", "see you next week",
                                          "conference")):
                    run["ending"] = True
                    # Give the room a few turns to settle the lab-meeting question
                    # before Zarifeh posts. Relative to the current turn count.
                    run["ending_turns"] = turns + 3
                    emit(run, type="narrator", text="Jishnu heads off to catch his flight.")

            if run["finished"]:
                break

            check_arrivals(run)

            # Holding for Jishnu: nudge occasionally, but do not restart the
            # conversation. Only his reply (or several ignored nudges) releases it.
            if run["awaiting"]:
                pace = run.get("pace", PACE)
                if idle_since is None:
                    idle_since = time.monotonic()
                    emit(run, type="narrator", text="…the room waits for Jishnu.")
                elif time.monotonic() - idle_since > 14 * pace:
                    here = present(run) or NAMES
                    nudger = random.choice([n for n in ("Sanjyot", "Swapnil", "Zarifeh")
                                            if n in here] or here)
                    line = speak(run, nudger) or "Jishnu, you've gone quiet on us — thoughts?"
                    beat(run, line)
                    run["log"].append(f"{nudger}: {line}")
                    emit(run, type="say", who=nudger, text=line, nudge=True)
                    run["nudges"] += 1
                    idle_since = time.monotonic()
                    if run["nudges"] >= 2:
                        run["awaiting"] = False
                        run["nudges"] = 0
                        emit(run, type="narrator", text="…the room drifts back to its own work.")
                run["stop"].wait(1.0)
                continue

            who = director(run)
            if not who:
                # A brief natural lull, not a hold. Only a direct question from
                # Jishnu puts the room into the waiting state.
                run["stop"].wait(1.2 * run.get("pace", PACE))
                continue

            # One or two people speak; two means genuinely concurrent inference.
            if len(who) == 2:
                emit(run, type="concurrent", who=who)
                with ThreadPoolExecutor(max_workers=2) as ex:
                    lines = list(ex.map(lambda n: (n, speak(run, n)), who))
            else:
                lines = [(who[0], speak(run, who[0]))]

            for name, line in lines:
                if not line:
                    emit(run, type="silent", who=name)
                    continue
                beat(run, line)
                run["log"].append(f"{name}: {line}")
                emit(run, type="say", who=name, text=line)

            if run["answer_budget"] > 0:
                run["answer_budget"] -= 1
                if run["answer_budget"] == 0:
                    run["awaiting"] = True
                    idle_since = None

            turns += 1
            # ~5 sim-minutes per turn: a 9-to-5 day lasts long enough to steer,
            # rather than burning to 5 PM in under a minute of real time.
            # Compress the morning so the room fills quickly, then slow down.
            if len(run["arrived"]) < len(PEOPLE):
                run["clock"] += random.randint(12, 20)
            else:
                run["clock"] += random.randint(3, 7)
            if random.random() < 0.07 and not run["ending"] and not run["potato"] and run["clock"] > 11 * 60:
                run["potato"] = True
                beat(run, "x" * 60)
                emit(run, type="narrator",
                     text="📧 Candy sends an E-mail: FUZZY POTATO - Outside 4001")
                run["stop"].wait(1.2 * run.get("pace", PACE))
                emit(run, type="narrator", text="The room empties instantly.")
                run["clock"] += 35
                run["stop"].wait(2.0 * run.get("pace", PACE))
                emit(run, type="narrator",
                     text=f"{clock_str(run['clock'])} — everyone drifts back in, holding plates.")
            elif not run["water"] and run["clock"] > 10 * 60 + 30 and random.random() < 0.16:
                run["water"] = True
                here = present(run) or NAMES
                who_w = random.choice(here)
                beat(run, "x" * 50)
                emit(run, type="narrator",
                     text=f"{who_w} gets up to fill their water bottle and asks if "
                          "anyone wants theirs filled too.")
            elif random.random() < 0.18 and not run["ending"]:
                here = present(run)
                pool = [t for t, who in EVENTS if who is None or who in here]
                if pool:
                    ev = random.choice(pool)
                    beat(run, ev)
                    run["log"].append(f"[{ev}]")
                    emit(run, type="narrator", text=ev)

            # The ending: once Jishnu has gone and the room has talked it through,
            # Zarifeh posts to Slack and the day winds down.
            if run["ending"] and turns >= run["ending_turns"]:
                body = ("— just confirming the next lab meeting is Akanksha's. "
                        "Posting here so it's on the record. ☕")
                posted = f"Hi {MENTION} {body}"      # real ping, via member ID
                shown = f"Hi {SHOW_MENTION} {body}"  # readable on screen
                # This posts to a real channel and pings a real person, so it needs
                # an explicit click. Nothing is sent without one.
                emit(run, type="slack_confirm", who="Zarifeh", text=shown,
                     channel=SLACK_CHANNEL, armed=bool(SLACK))
                approved = None
                try:
                    approved = run["slack_decision"].get(timeout=600)
                except queue.Empty:
                    approved = False
                if approved:
                    res = post_slack(posted)
                else:
                    res = {"sent": False, "reason": "not sent — declined at the confirmation step"}
                run["log"].append(f"Zarifeh posts to Slack: {shown}")
                emit(run, type="slack", who="Zarifeh", text=shown,
                     channel=SLACK_CHANNEL, **res)
                # The day winds down once the room has settled it.
                run["clock"] = max(run["clock"], 16 * 60 + 45)
                emit(run, type="narrator", text=f"{clock_str(run['clock'])} — the room starts packing up.")
                run["finished"] = True
                break
            run["stop"].wait(0.7 * run.get("pace", PACE))

        emit(run, type="status", text="done")
    except Exception as e:
        emit(run, type="error", text=f"{type(e).__name__}: {e}")
        emit(run, type="status", text="error")
    finally:
        run["stop"].set()
        run["q"].put(None)


PAGE = r"""<!doctype html><html><head><meta charset="utf-8">
<title>The Sun Room</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b0f14;color:#e6edf3;
 font:16px/1.55 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:12px 20px;border-bottom:1px solid #222c38;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
h1{font-size:18px;margin:0;font-weight:650}
.sub{color:#8b98a5;font-size:13px}
.clock{margin-left:auto;font-variant-numeric:tabular-nums;font-size:20px;font-weight:650;color:#ffd479}
.wrap{display:grid;grid-template-columns:260px 1fr;gap:16px;padding:16px 20px;max-width:1600px;margin:0 auto}
@media(max-width:900px){.wrap{grid-template-columns:1fr}}
.card{background:#121923;border:1px solid #222c38;border-radius:12px;padding:12px 14px}
.card h3{margin:0 0 8px;font-size:12px;letter-spacing:.7px;text-transform:uppercase;color:#8b98a5}
.p{display:flex;gap:9px;align-items:flex-start;padding:7px 8px;border-radius:9px;margin-bottom:5px;border:1px solid transparent}
.p .e{font-size:20px;line-height:1.1}
.p .n{font-weight:650;font-size:14px}
.p .r{font-size:11.5px;color:#8b98a5;line-height:1.35}
.p.talking{background:#1b2531;border-color:#ffd479}
.p.away{opacity:.33}
.p.away .r::after{content:' · not in yet';color:#ffd479}
#feed{height:62vh;overflow:auto;padding-right:4px}
.m{margin:11px 0;display:flex;gap:10px}
.m .av{font-size:22px;flex:0 0 auto}
.m .bod{flex:1}
.m .nm{font-weight:650;font-size:13.5px}
.m .tm{color:#64717f;font-size:11.5px;margin-left:7px;font-variant-numeric:tabular-nums}
.m .tx{font-size:15.5px;white-space:pre-wrap}
.m.pi .nm{color:#7ee787}
.m.pi .tx{background:#132018;border-left:3px solid #2ea043;padding:7px 11px;border-radius:0 8px 8px 0}
.nar{color:#8b98a5;font-style:italic;font-size:13.5px;margin:11px 0;padding-left:34px}
.slack{margin:14px 0;background:#1a1d29;border:1px solid #4A154B;border-radius:10px;padding:12px 14px}
.slack .hd{font-weight:700;color:#e01e5a;font-size:13px;margin-bottom:5px}
.slack .bd{font-size:15px}
.slack .st{margin-top:7px;font-size:12.5px}
.ok{color:#7ee787}.no{color:#ffa198}
.row{display:flex;gap:9px;margin-top:11px;flex-wrap:wrap}
input{flex:1;min-width:240px;padding:11px 13px;border-radius:9px;border:1px solid #222c38;background:#080b0f;color:#e6edf3;font-size:15.5px}
button{padding:11px 18px;border-radius:9px;border:0;background:#2ea043;color:#fff;font-size:15px;font-weight:600;cursor:pointer}
button.ghost{background:#222c38;color:#c9d1d9}
select{padding:11px 12px;border-radius:9px;border:1px solid #222c38;background:#0b1016;color:#c9d1d9;font-size:14.5px;cursor:pointer}
button:disabled{background:#222c38;color:#64717f;cursor:default}
.g{display:flex;gap:8px;flex-wrap:wrap;margin-top:9px}
.gg{background:#0b1016;border:1px solid #222c38;border-radius:8px;padding:5px 11px;font-size:12.5px;color:#8b98a5}
.gg b{color:#e6edf3;font-size:15px;font-variant-numeric:tabular-nums}
</style></head><body>
<header><h1>☀️ The Sun Room</h1>
<span class="sub">five colleagues · one local Qwen · you are Jishnu (PI)</span>
<span class="clock" id="clk">9:00 AM</span></header>
<div class="wrap">
 <div>
  <div class="card"><h3>In the room</h3><div id="ppl"></div>
   </div>
  <div class="card" style="margin-top:12px"><h3>Local LLM · __MODEL__</h3>
   <div class="g">
    <div class="gg">in engine <b id="run">0</b></div>
    <div class="gg">peak <b id="peak">0</b></div>
    <div class="gg">queued <b id="wait">0</b></div>
    <div class="gg">tok/s <b id="rate">0</b></div>
    <div class="gg">generated <b id="toks">0</b></div>
    <div class="gg">prompt tok <b id="ptoks">0</b></div>
    <div class="gg">prefix cache <b id="hit">0%</b></div>
    <div class="gg">kv cache <b id="kv">0%</b></div>
    <div class="gg">preemptions <b id="pre">0</b></div>
   </div>
  </div>
 </div>
 <div class="card">
  <h3>Group chat</h3>
  <div id="feed"><div class="nar">Press start — then talk to the room whenever you like.</div></div>
  <div class="row">
   <input id="msg" placeholder="Say something as Jishnu…" disabled>
   <button id="send" disabled>Send</button>
   <button id="leave" class="ghost" disabled>Leave for conference</button>
   <select id="pace" title="Conversation pace">
    <option value="1.9">🐢 Slow</option>
    <option value="1.0" selected>Normal</option>
    <option value="0.55">🐇 Brisk</option>
   </select>
  </div>
  <div class="row"><button id="go">Start the day</button>
   <button id="reset" class="ghost" disabled>↻ Reset</button></div>
 </div>
</div>
<script>
const P=__PEOPLE__, el=i=>document.getElementById(i); let es=null, rid=null;
el('ppl').innerHTML=Object.entries(P).map(([n,v])=>
 `<div class="p${v.arrives>540?' away':''}" id="p-${n}"><div class="e">${v.emoji}</div><div><div class="n">${n}</div><div class="r">${v.role}</div></div></div>`).join('');
const IN=new Set(Object.entries(P).filter(([n,v])=>v.arrives<=540).map(([n])=>n));
function add(h){const f=el('feed');f.insertAdjacentHTML('beforeend',h);f.scrollTop=f.scrollHeight;}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function talking(ns){Object.keys(P).forEach(n=>el('p-'+n).className='p'+(IN.has(n)?'':' away'));
 (ns||[]).forEach(n=>{const e=el('p-'+n);if(e)e.className='p talking';});}
el('go').onclick=async()=>{
 el('go').disabled=true; el('feed').innerHTML='';
 IN.clear(); Object.entries(P).forEach(([n,v])=>{if(v.arrives<=540)IN.add(n);
  const e=el('p-'+n); if(e) e.className='p'+(v.arrives<=540?'':' away');});
 const r=await fetch('/api/start',{method:'POST'}); rid=(await r.json()).run_id;
 el('msg').disabled=false; el('send').disabled=false; el('leave').disabled=false;
 el('reset').disabled=false; el('msg').focus();
 es=new EventSource('/api/events?run='+rid);
 es.onmessage=e=>{const d=JSON.parse(e.data);
  if(d.clock!==undefined){const h=Math.floor(d.clock/60),m=d.clock%60,ap=h<12?'AM':'PM',hh=h>12?h-12:h;
   el('clk').textContent=hh+':'+String(m).padStart(2,'0')+' '+ap;}
  if(d.type==='metrics'){el('run').textContent=d.running;el('peak').textContent=d.peak;
   el('wait').textContent=d.waiting;el('rate').textContent=d.rate;
   el('toks').textContent=d.toks.toLocaleString();el('ptoks').textContent=d.prompt.toLocaleString();
   el('hit').textContent=d.hit+'%';el('kv').textContent=(d.kv*100).toFixed(1)+'%';
   el('pre').textContent=d.preempt;}
  if(d.type==='arrive'){IN.add(d.who);const e=el('p-'+d.who);if(e)e.className='p';}
  if(d.type==='concurrent'){talking(d.who);}
  if(d.type==='say'){talking([d.who]);
   const av=d.pi?'🧑‍🏫':(P[d.who]?P[d.who].emoji:'💬');
   add(`<div class="m ${d.pi?'pi':''}"><div class="av">${av}</div><div class="bod">
    <div><span class="nm">${esc(d.who)}</span><span class="tm">${el('clk').textContent}</span></div>
    <div class="tx">${esc(d.text)}</div></div></div>`);}
  if(d.type==='narrator'){talking([]);add(`<div class="nar">${esc(d.text)}</div>`);}
  if(d.type==='slack_confirm'){talking([]);
   add(`<div class="slack" id="confirm"><div class="hd">${esc(d.channel)} — send this?</div>
    <div class="bd">${esc(d.text)}</div>
    <div class="st" style="color:#ffd479">${d.armed?'This will post for real and ping them.':'No webhook configured — this would not actually send.'}</div>
    <div class="row"><button id="sendslack">Send to Slack</button>
     <button id="skipslack" class="ghost">Don't send</button></div></div>`);
   const dec=a=>{const c=el('confirm'); if(c)c.querySelector('.row').innerHTML=
     '<span class="st" style="color:#8b98a5">'+(a?'sending…':'declined')+'</span>';
    fetch('/api/slack',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({run:rid,approve:a})});};
   el('sendslack').onclick=()=>dec(true); el('skipslack').onclick=()=>dec(false);}
  if(d.type==='slack'){talking([]);
   add(`<div class="slack"><div class="hd">${esc(d.channel||'#jamming-with-jishnu')}</div>
    <div class="bd">${esc(d.text)}</div>
    <div class="st ${d.sent?'ok':'no'}">${d.sent?'✓ actually posted to Slack (HTTP '+d.status+')':'⚠ '+esc(d.reason||'not sent')}</div></div>`);}
  if(d.type==='error'){add(`<div class="nar" style="color:#ffa198">${esc(d.text)}</div>`);}
  if(d.type==='status'&&(d.text==='done'||d.text==='error')){talking([]);
   el('msg').disabled=true;el('send').disabled=true;el('leave').disabled=true;
   el('reset').disabled=false;el('go').disabled=false;es.close();}
 };
};
async function say(t){ if(!t||!rid)return; el('msg').value='';
 await fetch('/api/say',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({run:rid,text:t})}); }
el('reset').onclick=async()=>{
 if(es){try{es.close()}catch(e){}}
 if(rid){try{await fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({run:rid})})}catch(e){}}
 rid=null; el('go').disabled=false; el('msg').disabled=true; el('send').disabled=true;
 el('leave').disabled=true; el('reset').disabled=true;
 el('clk').textContent='9:00 AM'; el('dot').className='dot'; el('st').textContent='idle';
 ['run','peak','wait','toks','ptoks','pre'].forEach(i=>el(i).textContent='0');
 el('rate').textContent='0'; el('hit').textContent='0%'; el('kv').textContent='0%';
 el('feed').innerHTML='<div class="nar">Reset. Press start for a new day.</div>';
 el('go').click();
};
el('send').onclick=()=>say(el('msg').value.trim());
el('msg').addEventListener('keydown',e=>{if(e.key==='Enter')say(el('msg').value.trim());});
el('leave').onclick=()=>say("Alright guys, my flight to London is soon and my Uber is here. See you guys next week!");
el('pace').onchange=()=>{ if(!rid)return; fetch('/api/pace',{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify({run:rid,pace:parseFloat(el('pace').value)})}); };
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            meta = {n: {"emoji": v["emoji"], "role": v["role"],
                        "arrives": v.get("arrives", 540)} for n, v in PEOPLE.items()}
            self._send(PAGE.replace("__PEOPLE__", json.dumps(meta))
                       .replace("__MODEL__", MODEL).encode(),
                       "text/html; charset=utf-8")
            return
        if u.path == "/api/events":
            with LOCK:
                run = RUNS.get(parse_qs(u.query).get("run", [""])[0])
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
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if u.path == "/api/start":
            rid = uuid.uuid4().hex[:12]
            run = {"q": queue.Queue(), "inbox": queue.Queue(), "log": [],
                   "clock": 9 * 60, "stop": threading.Event(), "ending": False, "pace": PACE,
                   "finished": False, "ending_turns": 0, "arrived": set(), "potato": False, "awaiting": False, "nudges": 0, "answer_budget": 0,
                   "water": False, "slack_decision": queue.Queue()}
            with LOCK:
                RUNS[rid] = run
            threading.Thread(target=sampler, args=(run,), daemon=True).start()
            threading.Thread(target=simulate, args=(run,), daemon=True).start()
            self._send(json.dumps({"run_id": rid}).encode()); return
        if u.path == "/api/slack":
            with LOCK:
                run = RUNS.get(payload.get("run", ""))
            if run:
                run["slack_decision"].put(bool(payload.get("approve")))
            self._send(b'{"ok":true}'); return
        if u.path == "/api/stop":
            with LOCK:
                run = RUNS.pop(payload.get("run", ""), None)
            if run:
                run["stop"].set()
                run["q"].put(None)
            self._send(b'{"ok":true}'); return
        if u.path == "/api/pace":
            with LOCK:
                run = RUNS.get(payload.get("run", ""))
            if run:
                try:
                    run["pace"] = max(0.2, min(4.0, float(payload.get("pace", PACE))))
                except Exception:
                    pass
            self._send(b'{"ok":true}'); return
        if u.path == "/api/say":
            with LOCK:
                run = RUNS.get(payload.get("run", ""))
            if not run:
                self.send_error(404); return
            text = (payload.get("text") or "").strip()
            if text:
                run["inbox"].put(text)
            self._send(b'{"ok":true}'); return
        self.send_error(404)


if __name__ == "__main__":
    print(f"Sun Room on http://127.0.0.1:7000  (slack={'configured' if SLACK else 'not configured'})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 7000), H).serve_forever()
