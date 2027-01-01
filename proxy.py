import json, os, sys, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def up_base():
    p = os.path.expanduser("~/endpoint.txt")
    if os.path.exists(p):
        return open(p).read().strip().rstrip("/")
    return os.environ.get("MODEL_BASE", "").rstrip("/")

MAXTOK = int(os.environ.get("MAX_TOK", "1200"))

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a):
        pass
    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        base = up_base()
        try:
            with urllib.request.urlopen(base + self.path.replace("/v1", "", 1), timeout=30) as r:
                self._send(200, json.loads(r.read().decode() or "{}"))
        except Exception as e:
            self._send(200, {"object": "list", "data": [{"id": "local", "object": "model"}], "note": str(e)})
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            self._send(400, {"error": {"message": "bad json: " + str(e)}})
            return
        body["stream"] = True
        mt = body.get("max_tokens")
        if mt is None or int(mt) < 0 or int(mt) > MAXTOK:
            body["max_tokens"] = MAXTOK
        base = up_base()
        path = self.path if self.path.startswith("/v1") else "/v1/chat/completions"
        req = urllib.request.Request(base + path.replace("/v1", "", 1), data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        parts = []
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                for raw in r:
                    line = raw.decode("utf-8", "ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    d = line[5:].strip()
                    if d == "[DONE]":
                        break
                    try:
                        obj = json.loads(d)
                    except Exception:
                        continue
                    for ch in obj.get("choices", []):
                        piece = (ch.get("delta") or {}).get("content") or ""
                        if piece:
                            parts.append(piece)
        except Exception as e:
            self._send(502, {"error": {"message": "proxy: " + str(e)}})
            return
        self._send(200, {"id": "proxy-1", "object": "chat.completion", "model": body.get("model", "m"),
                         "choices": [{"index": 0, "finish_reason": "stop",
                                      "message": {"role": "assistant", "content": "".join(parts)}}]})

if __name__ == "__main__":
    port = int(os.environ.get("PROXY_PORT", "8091"))
    print("proxy on 127.0.0.1:%d -> %s (max_tokens cap %d)" % (port, up_base(), MAXTOK), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
