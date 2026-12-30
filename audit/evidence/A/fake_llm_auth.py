"""Loopback fake of the OpenAI chat + embeddings API, for offline testing.

Run:  python fake_llm.py --port 8700 [--script script.json]

script.json (optional) is a list of responses consumed in order by
/chat/completions; when it runs out, the default behaviour applies. Each item:
  {"content": "..."}                                   plain answer
  {"tool_calls": [{"name": "web_scraper", "args": {"url": "..."}}]}
  {"status": 429}                                      HTTP error
  {"sleep": 30, "content": "..."}                      slow answer
Add "loop": true to an item to repeat it forever.

Extra endpoints:
  POST /_script  replace the script (JSON list)
  GET  /_log     every request body received so far (JSON list)
  POST /_reset   clear log and script
"""
import argparse
import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
SCRIPT: list = []
LOG: list = []

DEFAULT = "# Test Research Report\n\n## Executive Summary\nDeterministic fake answer.\n\n## References\n- none"


def embed(text: str, dim: int = 64):
    h = hashlib.sha256(str(text).encode()).digest()
    return [(h[i % 32] - 128) / 128 for i in range(dim)]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == "/_log":
            return self._send(200, LOG)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
        if self.path == "/_script":
            with LOCK:
                SCRIPT[:] = body
            return self._send(200, {"ok": True})
        if self.path == "/_reset":
            with LOCK:
                SCRIPT.clear()
                LOG.clear()
            return self._send(200, {"ok": True})
        if self.path.endswith("/embeddings"):
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            with LOCK:
                LOG.append({"path": self.path, "n_inputs": len(inputs), "input": inputs, "auth": self.headers.get("Authorization"), "t": time.time()})
            return self._send(200, {"object": "list", "model": body.get("model"), "data": [
                {"object": "embedding", "index": i, "embedding": embed(t)} for i, t in enumerate(inputs)],
                "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        if self.path.endswith("/chat/completions"):
            with LOCK:
                LOG.append({"path": self.path, "body": body, "auth": self.headers.get("Authorization"), "t": time.time()})
                item = {}
                if SCRIPT:
                    item = SCRIPT[0] if SCRIPT[0].get("loop") else SCRIPT.pop(0)
                n = len(LOG)
            if item.get("sleep"):
                time.sleep(item["sleep"])
            if item.get("status"):
                return self._send(item["status"], {"error": {"message": item.get("message", "fake error"),
                                                             "type": "fake"}}, {"retry-after": "0"})
            msg = {"role": "assistant", "content": item.get("content", DEFAULT)}
            if item.get("echo"):
                msg["content"] = "thinking about: " + next(m["content"] for m in body["messages"] if m["role"] == "user")
            if item.get("tool_calls"):
                msg["content"] = item.get("content", "")
                msg["tool_calls"] = [
                    {"id": f"call_{n}_{i}", "type": "function",
                     "function": {"name": c["name"], "arguments": json.dumps(c.get("args", {}))}}
                    for i, c in enumerate(item["tool_calls"])]
            return self._send(200, {
                "id": f"fake-{n}", "object": "chat.completion", "created": int(time.time()),
                "model": body.get("model"),
                "choices": [{"index": 0, "message": msg,
                             "finish_reason": item.get("finish_reason",
                                                       "tool_calls" if item.get("tool_calls") else "stop")}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8700)
    ap.add_argument("--script")
    args = ap.parse_args()
    if args.script:
        SCRIPT[:] = json.load(open(args.script))
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
