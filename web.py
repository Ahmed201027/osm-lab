#!/usr/bin/env python3
"""Web wrapper around the `osm` CLI so it can be driven from a phone.

Stdlib only. One page: target + task -> runs `osm -task ... -url ... -scope ...`
against the local llama-server, streams the output, and shows the run's report.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OSM = os.environ.get("OSM_BIN", "/content/osm/osm")
ENDPOINT = os.environ.get("OSM_ENDPOINT", "http://127.0.0.1:8090/v1")
RUNS = os.environ.get("OSM_RUNS", "/content/runs")
PORT = int(os.environ.get("OSM_PORT", "8000"))
MAX_LINES = 4000

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")


def strip_ansi(s):
    return ANSI.sub("", s)


JOBS = {}
LOCK = threading.Lock()


def add_line(job, line):
    line = strip_ansi(line).rstrip()
    if not line:
        return
    job["log"].append(line)
    if len(job["log"]) > MAX_LINES:
        del job["log"][: len(job["log"]) - MAX_LINES]


def run_job(job):
    out = os.path.join(RUNS, job["id"])
    os.makedirs(out, exist_ok=True)
    cmd = [OSM, "-task", job["task"], "-out", out, "-endpoint", ENDPOINT,
           "-ctx", "8192", "-max-steps", "8", "-max-calls", "40"]
    if job["url"]:
        cmd += ["-url", job["url"]]
    if job["scope"]:
        cmd += ["-scope", job["scope"]]
    if job["look"]:
        cmd += ["-look"]
    env = dict(os.environ, TERM="dumb", NO_COLOR="1", HOME=os.environ.get("HOME","/home/codespace"))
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
        job["code"] = -1
    job["status"] = "done"


PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>osm</title><style>
body{font-family:system-ui,Tahoma,sans-serif;margin:0;background:#0e1116;color:#e6e9ef}
header{padding:12px 14px;background:#161b23;border-bottom:1px solid #232a36;position:sticky;top:0;z-index:2}
h1{font-size:16px;margin:0}
small{color:#8b93a7}
main{padding:12px 14px 40px;max-width:860px;margin:0 auto}
label{display:block;font-size:13px;color:#9aa3b5;margin:10px 0 4px}
input{width:100%;box-sizing:border-box;background:#0e1116;border:1px solid #2a3242;color:#e6e9ef;border-radius:9px;padding:10px;font-size:15px}
.row{display:flex;gap:8px;align-items:center;margin-top:12px}
button{background:#2f6df6;color:#fff;border:0;border-radius:9px;padding:11px 18px;font-size:15px;flex:1}
button:disabled{opacity:.5}
pre{background:#0b0e13;border:1px solid #1e2531;border-radius:10px;padding:12px;font-size:12px;line-height:1.5;white-space:pre-wrap;word-break:break-word;direction:ltr;text-align:left;max-height:65vh;overflow:auto}
</style></head><body>
<header><h1>osm · وكيل الأمن على موديلك</h1><small id="stat">جاهز</small></header>
<main>
<label>الهدف (لينك)</label><input id="url" value="https://demo.testfire.net" dir="ltr">
<label>المهمة</label><input id="task" value="find security issues and report what you find">
<label>النطاق (scope)</label><input id="scope" value="demo.testfire.net" dir="ltr">
<div class="row"><label style="margin:0"><input type="checkbox" id="look" checked style="width:auto"> قراءة بس (GET فقط)</label></div>
<div class="row"><button id="b">شغّل</button></div>
<pre id="log">…</pre>
</main>
<script>
const b=document.getElementById('b'),stat=document.getElementById('stat'),log=document.getElementById('log');
let job=null,timer=null;
b.onclick=async()=>{
  b.disabled=true; stat.textContent='شغال…'; log.textContent='';
  const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({url:document.getElementById('url').value.trim(),
                         task:document.getElementById('task').value.trim(),
                         scope:document.getElementById('scope').value.trim(),
                         look:document.getElementById('look').checked})});
  const j=await r.json();
  if(j.error){stat.textContent=j.error;b.disabled=false;return;}
  job=j.id; timer=setInterval(poll,1500);
};
async function poll(){
  const r=await fetch('/api/log/'+job); const j=await r.json();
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
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/api/health":
            return self._send(200, json.dumps({"ok": True, "osm": os.path.exists(OSM), "endpoint": ENDPOINT}))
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
        jid = uuid.uuid4().hex[:8]
        job = {"id": jid, "task": task[:2000], "url": (d.get("url") or "").strip(),
               "scope": (d.get("scope") or "").strip(), "look": bool(d.get("look")),
               "log": [], "status": "running", "code": None}
        with LOCK:
            JOBS[jid] = job
        threading.Thread(target=run_job, args=(job,), daemon=True).start()
        return self._send(200, json.dumps({"id": jid}))


if __name__ == "__main__":
    os.makedirs(RUNS, exist_ok=True)
    print("web on :%d, osm=%s, endpoint=%s" % (PORT, OSM, ENDPOINT), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
