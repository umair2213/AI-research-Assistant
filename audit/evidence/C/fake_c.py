"""Specialist C loopback fake (port 8751 only).

One server that is (a) a fake OpenAI chat/embeddings API and (b) an HTTP *proxy*
target for the two plain-http services the app uses (export.arxiv.org and
en.wikipedia.org), so their failure modes can be simulated without touching them.

POST /_ctl   merge a JSON dict into the control state
POST /_reset reset control state and log
GET  /_log   all requests
"""
import json
import math
import re
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

LOCK = threading.Lock()
LOG: list = []
DEFAULTS = {"script": [], "embed_status": 0, "embed_dim": 64, "bad_keys": [],
            "arxiv": "ok", "wiki": "ok", "chat_content": "# Fake report\n\nbody"}
CTL = dict(DEFAULTS)


def embed(text, dim):
    """Bag-of-words hash embedding: texts sharing words really are closer."""
    v = [0.0] * dim
    for w in re.findall(r"\w+", str(text).lower()):
        v[zlib.crc32(w.encode()) % dim] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


ARXIV_OK = """<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/0000.00001</id><published>2026-01-01T00:00:00Z</published>
<title>Fake Paper About Testing</title><summary>%s</summary><author><name>Ada Lovelace</name></author></entry></feed>""" % ("abstract words " * 20)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype="application/json"):
        if not isinstance(data, bytes):
            data = (data if isinstance(data, str) else json.dumps(data)).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("retry-after", "0")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == "/_log":
            return self._send(200, LOG)
        u = urlsplit(self.path)
        with LOCK:
            LOG.append({"path": self.path[:300], "len": len(self.path), "t": time.time(), "kind": "proxy"})
        if u.hostname == "export.arxiv.org":
            mode = CTL["arxiv"]
            if mode == "ok":
                return self._send(200, ARXIV_OK, "application/atom+xml")
            if mode == "503":
                return self._send(503, "Retry later", "text/plain")
            if mode == "html":
                return self._send(200, "<html><body><p>Captive portal<br></body></html>", "text/html")
            if mode == "truncated":
                return self._send(200, ARXIV_OK[:200], "application/atom+xml")
            if mode == "emptytitle":
                return self._send(200, ARXIV_OK.replace("Fake Paper About Testing", ""), "application/atom+xml")
            if mode == "errorentry":
                return self._send(200, ARXIV_OK.replace("Fake Paper About Testing", "Error").replace(
                    "http://arxiv.org/abs/0000.00001", "http://arxiv.org/api/errors#max_results_must_be_non-negative"),
                    "application/atom+xml")
        if u.hostname == "en.wikipedia.org":
            mode = CTL["wiki"]
            if mode == "503":
                return self._send(503, "<html>Service unavailable</html>", "text/html")
            if mode.startswith("sleep:"):
                time.sleep(float(mode.split(":")[1]))
            q = parse_qs(u.query)
            if "search" in q.get("list", [""])[0]:
                return self._send(200, {"query": {"search": []}})
            return self._send(200, {"query": {"search": []}})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
        if self.path == "/_ctl":
            with LOCK:
                CTL.update(body)
            return self._send(200, {"ok": True})
        if self.path == "/_reset":
            with LOCK:
                CTL.clear()
                CTL.update(json.loads(json.dumps(DEFAULTS)))
                LOG.clear()
            return self._send(200, {"ok": True})
        key = self.headers.get("Authorization", "").replace("Bearer ", "")
        if self.path.endswith("/embeddings"):
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            with LOCK:
                LOG.append({"kind": "embed", "key": key, "n": len(inputs), "model": body.get("model"),
                            "t": time.time()})
            if key in CTL["bad_keys"]:
                return self._send(401, {"error": {"message": "Invalid API key (fake)", "type": "auth"}})
            if CTL["embed_status"]:
                return self._send(CTL["embed_status"], {"error": {"message": "fake embedding outage"}})
            return self._send(200, {"object": "list", "model": body.get("model"), "data": [
                {"object": "embedding", "index": i, "embedding": embed(t, CTL["embed_dim"])}
                for i, t in enumerate(inputs)], "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        if self.path.endswith("/chat/completions"):
            with LOCK:
                LOG.append({"kind": "chat", "key": key, "body": body, "t": time.time()})
                item = CTL["script"].pop(0) if CTL["script"] else {}
                n = len(LOG)
            if item.get("status"):
                return self._send(item["status"], {"error": {"message": "fake error"}})
            msg = {"role": "assistant", "content": item.get("content", CTL["chat_content"])}
            if item.get("tool_calls"):
                msg["content"] = item.get("content", "")
                msg["tool_calls"] = [{"id": f"call_{n}_{i}", "type": "function",
                                      "function": {"name": c["name"], "arguments": json.dumps(c.get("args", {}))}}
                                     for i, c in enumerate(item["tool_calls"])]
            return self._send(200, {"id": f"f{n}", "object": "chat.completion", "created": 0,
                                    "model": body.get("model"),
                                    "choices": [{"index": 0, "message": msg,
                                                 "finish_reason": "tool_calls" if item.get("tool_calls") else "stop"}],
                                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8751), H)
    srv.daemon_threads = True
    srv.serve_forever()
