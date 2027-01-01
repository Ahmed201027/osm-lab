import json, os, sys, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def up_base():
    p = os.path.expanduser("~/endpoint.txt")
    if os.path.exists(p):
        return open(p).read().strip().rstrip("/")
    return os.environ.get("MODEL_BASE", "").rstrip("/")


MAXTOK = int(os.environ.get("MAX_TOK", "1200"))


def cap_tok(body):
    mt = body.get("max_tokens")
    if mt is None or not isinstance(mt, int) or mt < 0 or mt > MAXTOK:
        body["max_tokens"] = MAXTOK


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

    def _p(self):
        p = self.path[3:] if self.path.startswith("/v1") else self.path
        if up_base().endswith("text.pollinations.ai") and p.startswith("/chat/completions"):
            return "/openai"
        return p

    def do_GET(self):
        try:
            req = urllib.request.Request(up_base() + self._p(), method="GET")
            with urllib.request.urlopen(req, timeout=60) as r:
                self._send(200, json.loads(r.read().decode()))
        except Exception as e:
            self._send(502, {"error": {"message": "proxy: " + str(e)}})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        try:
            body = json.loads(raw.decode())
        except Exception:
            body = {}
        if not body.get("model"):
            body["model"] = os.environ.get("PROXY_MODEL", "openai")
        cap_tok(body)
        body.setdefault("repeat_penalty", 1.1)
        body.setdefault("presence_penalty", 0.3)
        body["stream_options"] = {"include_usage": True}
        body["stream"] = True
        kw = body.get("chat_template_kwargs") or {}
        kw["enable_thinking"] = False
        body["chat_template_kwargs"] = kw
        data = json.dumps(body).encode()
        req = urllib.request.Request(
            up_base() + self._p(), data=data,
            headers={"Content-Type": "application/json", "Accept": "text/event-stream", "User-Agent": "Mozilla/5.0 osm"},
            method="POST")
        parts, calls, reason, usage = [], {}, "stop", None
        r = None
        for attempt in range(3):
            try:
                r = urllib.request.urlopen(req, timeout=900)
                break
            except urllib.error.HTTPError as e:
                if e.code in (402, 429):
                    try:
                        e.read()
                    except Exception:
                        pass
                    if attempt < 2:
                        sys.stderr.write("free limit, waiting 50s\n")
                        time.sleep(50)
                        continue
                    self._send(429, {"error": {"message": "\u062d\u062f \u0627\u0644\u0645\u0648\u062f\u064a\u0644 \u0627\u0644\u0645\u062c\u0627\u0646\u064a \u062e\u0644\u0635\u060c \u0627\u0633\u062a\u0646\u0649 \u0634\u0648\u064a\u0629"}})
                    return
                self._send(502, {"error": {"message": "proxy: " + str(e)}})
                return
            except Exception as e:
                self._send(502, {"error": {"message": "proxy: " + str(e)}})
                return
        try:
            with r:
                for raw_line in r:
                    line = raw_line.decode("utf-8", "ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    d = line[5:].strip()
                    if d == "[DONE]":
                        break
                    try:
                        obj = json.loads(d)
                    except Exception:
                        continue
                    if obj.get("usage"):
                        usage = obj["usage"]
                    for ch in obj.get("choices", []):
                        fr = ch.get("finish_reason")
                        if fr:
                            reason = fr
                        delta = ch.get("delta") or {}
                        piece = delta.get("content") or ""
                        if piece:
                            parts.append(piece)
                        for tc in (delta.get("tool_calls") or []):
                            i = tc.get("index", 0)
                            slot = calls.setdefault(i, {"id": "", "type": "function",
                                                        "function": {"name": "", "arguments": ""}})
                            if tc.get("id"):
                                slot["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                slot["function"]["name"] += fn["name"]
                            if fn.get("arguments"):
                                slot["function"]["arguments"] += fn["arguments"]
        except Exception as e:
            self._send(502, {"error": {"message": "proxy: " + str(e)}})
            return
        text = "".join(parts)
        msg = {"role": "assistant", "content": text}
        if calls:
            msg["tool_calls"] = [calls[k] for k in sorted(calls)]
            if not text:
                msg["content"] = None
            reason = "tool_calls"
        out = {"id": "proxy-1", "object": "chat.completion",
               "model": body.get("model", "m"),
               "choices": [{"index": 0, "finish_reason": reason, "message": msg}]}
        if usage:
            out["usage"] = usage
        self._send(200, out)


if __name__ == "__main__":
    port = int(os.environ.get("PROXY_PORT", "8091"))
    print("proxy2 on 127.0.0.1:%d -> %s (cap %d)" % (port, up_base(), MAXTOK), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
