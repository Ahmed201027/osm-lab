#!/usr/bin/env python3
"""Web wrapper around the `osm` CLI so it can be driven from a phone.

Stdlib only. One page: target + task -> runs `osm -task ... -url ... -scope ...`
against the local llama-server, streams the output, and shows the run's report.
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OSM = os.environ.get("OSM_BIN", "/content/osm/osm")
ENDPOINT = os.environ.get("OSM_ENDPOINT", "http://127.0.0.1:8090/v1")
RUNS = os.environ.get("OSM_RUNS", "/content/runs")
PORT = int(os.environ.get("OSM_PORT", "8000"))
MAX_STEPS = "12"
MAX_LINES = 4000

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")


def strip_ansi(s):
    return ANSI.sub("", s)


def host_of(u):
    """Turn a url or a bare host into the bare host, lowercase."""
    u = (u or "").strip()
    if not u:
        return ""
    if "//" not in u:
        u = "http://" + u
    m = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://([^/?#]+)", u)
    h = (m.group(1) if m else "")
    h = h.split("@")[-1].split(":")[0].strip(".").lower()
    return h


JOBS = {}
LOCK = threading.Lock()


def add_line(job, line):
    line = strip_ansi(line).rstrip()
    if not line:
        return
    job["log"].append(line)
    if len(job["log"]) > MAX_LINES:
        del job["log"][: len(job["log"]) - MAX_LINES]


def build_task(task, host):
    """Put the target host in front of the task so the model cannot pick its own."""
    if not host:
        return task
    rule = (
        "TARGET RULE (must follow): the only host you may touch is %s. "
        "Every url, victim, attacker, inject_url, callback and body you pass to any tool "
        "must use %s. Any other host (localhost, example.org, or anything else) is "
        "rejected and wastes a step.\n"
        "TASK: %s" % (host, host, task)
    )
    return rule


def model_ok():
    try:
        req = urllib.request.Request(ENDPOINT.rstrip("/") + "/models", method="GET")
        with urllib.request.urlopen(req, timeout=4) as r:
            return 200 <= getattr(r, "status", 200) < 300
    except Exception:
        return False


def run_job(job):
    out = os.path.join(RUNS, job["id"])
    os.makedirs(out, exist_ok=True)
    t = build_task(job["task"], job["host"])
    if job.get("url") and job["url"] not in t:
        t += "\nTARGET: " + job["url"]
    cmd = [OSM, "-task", t, "-out", out,
           "-endpoint", ENDPOINT, "-ctx", "8192", "-max-steps", MAX_STEPS,
           "-max-calls", "40"]
    if job["url"]:
        cmd += ["-url", job["url"]]
    if job["scope"]:
        cmd += ["-scope", job["scope"]]
    if job["look"]:
        cmd += ["-look"]
    env = dict(os.environ, TERM="dumb", NO_COLOR="1", HOME=os.path.expanduser("~"))
    add_line(job, "$ " + " ".join(cmd))
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, bufsize=1, env=env, cwd=out)
        for line in p.stdout:
            add_line(job, line)
        p.wait()
        job["code"] = p.returncode
        add_line(job, "\n[انتهى، كود %d]" % p.returncode)
        for name in ("report.md", "REPORT.md", "report.json", "state.json"):
            f = os.path.join(out, name)
            if os.path.exists(f):
                add_line(job, "\n=== %s ===\n" % name)
                try:
                    with open(f, errors="replace") as fh:
                        add_line(job, fh.read()[:12000])
                except Exception as e:
                    add_line(job, repr(e))
    except Exception as e:
        add_line(job, "فشل التشغيل: %r" % (e,))
    finally:
        job["status"] = "done"
        if job.get("code") is None:
            job["code"] = -1
        job["code"] = -1
    job["status"] = "done"


PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark">
<title>osm</title><style>
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#0e1116;color:#e6e9ef;font-family:system-ui,Tahoma,sans-serif;overflow-x:hidden}
header{position:sticky;top:0;z-index:5;background:#161b23;border-bottom:1px solid #232a36;
  padding:10px 14px;display:flex;justify-content:space-between;align-items:center;gap:10px}
h1{font-size:15px;margin:0;line-height:1.3}
small{color:#8b93a7;font-size:12px;white-space:nowrap}
main{padding:12px 12px 28px;max-width:820px;margin:0 auto;width:100%}
label{display:block;font-size:13px;color:#9aa3b5;margin:14px 0 6px}
input{display:block;width:100%;max-width:100%;min-width:0;background:#0e1116;border:1px solid #2a3242;
  color:#e6e9ef;border-radius:10px;padding:12px;font-size:16px;line-height:1.3}
input:focus{outline:none;border-color:#2f6df6}
.hint{color:#6f7a90;font-size:11px;margin-top:5px;line-height:1.4}
.row{display:flex;gap:10px;align-items:center;margin-top:16px}
.check{display:flex;gap:9px;align-items:center;font-size:14px;color:#c3cad8;margin:0}
.check input{width:20px;height:20px;margin:0;flex:0 0 auto}
button{display:block;width:100%;background:#2f6df6;color:#fff;border:0;border-radius:10px;
  min-height:50px;font-size:17px;font-weight:600;margin-top:18px;padding:12px}
button:disabled{opacity:.55}
#banner{display:none;margin-top:12px;padding:10px 12px;border-radius:10px;background:#3a1d1d;
  border:1px solid #6b2b2b;color:#ffb4b4;font-size:13px;line-height:1.45}
#log{background:#0b0e13;border:1px solid #1e2531;border-radius:10px;padding:10px;margin:16px 0 0;
  font-size:12px;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;
  direction:ltr;text-align:left;height:38vh;min-height:180px;max-height:38vh;overflow:auto;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
@media(max-width:600px){
  main{padding:10px 10px 24px}
  h1{font-size:14px}
  #log{height:34vh;max-height:34vh;font-size:11px;padding:9px}
}
</style></head><body>
<header><h1>osm · وكيل الأمن على موديلك</h1><small id="stat">جاهز</small></header>
<main>
<div id="banner">الموديل مش متصل دلوقتي. شغّل كولاب الأول (سيرفر الموديل + النفق) وبعدين اضغط شغّل.</div>
<label for="url">الهدف (لينك)</label>
<input id="url" dir="ltr" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false">
<label for="task">المهمة</label>
<input id="task">
<label for="scope">النطاق (scope)</label>
<input id="scope" dir="ltr" autocapitalize="off" autocorrect="off" spellcheck="false">
<div class="hint">اسم الدومين بس، من غير https:// ومن غير أي مسار.</div>
<div class="row"><label class="check"><input type="checkbox" id="look"> قراءة بس (GET فقط)</label></div>
<div class="hint">سيبها فاضية لو عايز فحص كامل يبعت بيانات (POST).</div>
<button id="b">شغّل</button>
<pre id="log">اللوج هيظهر هنا…</pre>
</main>
<script>
const $=function(i){return document.getElementById(i)};
const b=$('b'),stat=$('stat'),log=$('log'),banner=$('banner');
let job=null,timer=null;
function hostOf(u){try{return new URL(u.indexOf('//')<0?'http://'+u:u).hostname}catch(e){return ''}}
async function health(){
  try{
    const r=await fetch('/api/health');const j=await r.json();
    banner.style.display=j.model?'none':'block';
    if(!j.model&&b.disabled===false)stat.textContent='الموديل مش متصل';
    else if(!j.model)stat.textContent='شغال… (الموديل مش متصل)';
  }catch(e){}
}
health();setInterval(health,20000);
b.onclick=async function(){
  const url=$('url').value.trim();
  let scope=$('scope').value.trim();
  if(!scope)scope=hostOf(url);
  b.disabled=true;stat.textContent='شغال…';log.textContent='';
  const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({url:url,task:$('task').value.trim(),scope:scope,look:$('look').checked})});
  const j=await r.json();
  if(j.error){stat.textContent=j.error;b.disabled=false;return;}
  job=j.id;timer=setInterval(poll,1500);
};
async function poll(){
  const r=await fetch('/api/log/'+job);const j=await r.json();
  log.textContent=j.log.join('\\n');
  log.scrollTop=log.scrollHeight;
  if(j.status!=='running'){clearInterval(timer);b.disabled=false;stat.textContent='خلص (كود '+j.code+')';}
}
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/api/health":
            return self._send(200, json.dumps({
                "ok": True,
                "osm": os.path.exists(OSM),
                "endpoint": ENDPOINT,
                "model": model_ok(),
            }))
        m = re.match(r"^/api/log/(\w+)$", self.path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._send(404, '{"error":"no such job"}')
            return self._send(200, json.dumps(job, ensure_ascii=False))
        return self._send(404, '{"error":"not found"}')

    def do_POST(self):
        if self.path != "/api/run":
            return self._send(404, '{"error":"not found"}')
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, '{"error":"bad json"}')
        task = (d.get("task") or "").strip()
        if not task:
            return self._send(400, '{"error":"اكتب المهمة"}')
        url = (d.get("url") or "").strip()
        scope = (d.get("scope") or "").strip()
        host = host_of(scope) or host_of(url)
        if not host:
            return self._send(400, '{"error":"اكتب الدومين في خانة النطاق"}')
        jid = uuid.uuid4().hex[:8]
        job = {"id": jid, "task": task[:2000], "url": url, "scope": host,
               "host": host, "look": bool(d.get("look")),
               "log": [], "status": "running", "code": None}
        with LOCK:
            JOBS[jid] = job
        threading.Thread(target=run_job, args=(job,), daemon=True).start()
        return self._send(200, json.dumps({"id": jid, "host": host}))


if __name__ == "__main__":
    os.makedirs(RUNS, exist_ok=True)
    print("web on :%d, osm=%s, endpoint=%s" % (PORT, OSM, ENDPOINT), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
