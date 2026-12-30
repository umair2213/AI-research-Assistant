"""Scriptable loopback fake (OpenAI chat+embeddings, Anthropic /v1/messages). Port 8741.

POST /_script {"<role>": [item, ...]}  role: supervisor|researcher|reporter|editor|summarizer|embeddings
GET  /_log   POST /_reset
item keys: status, message, retry_after, sleep, drop, raw_body, body, content, tool_calls[{name,args|raw_args}],
           finish_reason, loop
A model name "beh:status=429;retry_after=60" / "beh:drop" / "beh:hang" / "beh:raw=..." is stateless.
"""
import hashlib, json, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
SCRIPT, LOG = {}, []
DEFAULT = "# Test Research Report\n\n## Executive Summary\nDeterministic fake answer.\n\n## References\n- none"


def embed(t):
    h = hashlib.sha256(str(t).encode()).digest()
    return [(h[i % 32] - 128) / 128 for i in range(64)]


def role_of(body):
    text = json.dumps(body)
    sysm = ""
    for m in body.get("messages", []):
        if m.get("role") == "system":
            sysm = json.dumps(m.get("content")); break
    sysm = sysm or json.dumps(body.get("system", ""))
    if "You are the supervisor" in sysm: return "supervisor"
    if "expert research agent" in sysm: return "researcher"
    if "expert research writer" in sysm: return "reporter"
    if "careful editor" in sysm: return "editor"
    if "Summarise the following text" in text: return "summarizer"
    return "other"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, obj, headers=None, raw=None):
        data = raw.encode() if raw is not None else json.dumps(obj).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == "/_log":
            with LOCK: snap = list(LOG)
            return self._send(200, snap)
        self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
        if self.path == "/_script":
            with LOCK:
                SCRIPT.clear(); SCRIPT.update(body)
            return self._send(200, {"ok": True})
        if self.path == "/_reset":
            with LOCK:
                SCRIPT.clear(); LOG.clear()
            return self._send(200, {"ok": True})
        model = body.get("model", "")
        is_emb = self.path.endswith("/embeddings")
        role = "embeddings" if is_emb else role_of(body)
        item = {}
        with LOCK:
            LOG.append({"path": self.path, "role": role, "model": model, "t": time.time(),
                        "chars": len(json.dumps(body)), "body": None if is_emb else body})
            n = len(LOG)
            q = SCRIPT.get(role)
            if q:
                item = q[0] if q[0].get("loop") else q.pop(0)
        if model.startswith("beh:"):
            item = {}
            for part in model[4:].split(";"):
                k, _, v = part.partition("=")
                item[k] = int(v) if k in ("status", "retry_after") else (v or True)
        if item.get("hang"):
            time.sleep(10 ** 6)
        if item.get("sleep"):
            time.sleep(item["sleep"])
        if item.get("drop"):
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        if "raw_body" in item:
            return self._send(200, None, raw=item["raw_body"])
        if "raw" in item:
            return self._send(200, None, raw=item["raw"])
        if "body" in item:
            return self._send(200, item["body"])
        if item.get("status"):
            hdr = {"retry-after": str(item["retry_after"])} if "retry_after" in item else {}
            return self._send(item["status"], {"type": "error", "error": {
                "message": item.get("message", "fake error"), "type": "fake"}}, hdr)
        if is_emb:
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            return self._send(200, {"object": "list", "model": model, "data": [
                {"object": "embedding", "index": i, "embedding": embed(t)} for i, t in enumerate(inputs)],
                "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        if self.path.endswith("/messages"):  # Anthropic
            blocks = item.get("content", DEFAULT)
            if isinstance(blocks, str):
                blocks = [{"type": "text", "text": blocks}]
            return self._send(200, {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": model,
                "content": blocks, "stop_reason": item.get("finish_reason", "end_turn"), "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1}})
        msg = {"role": "assistant", "content": item.get("content", None if item.get("tool_calls") else DEFAULT)}
        if item.get("tool_calls"):
            msg["tool_calls"] = [{"id": f"call_{n}_{i}", "type": "function", "function": {
                "name": c["name"], "arguments": c.get("raw_args", json.dumps(c.get("args", {})))}}
                for i, c in enumerate(item["tool_calls"])]
        self._send(200, {"id": f"fake-{n}", "object": "chat.completion", "created": int(time.time()), "model": model,
            "choices": [{"index": 0, "message": msg, "finish_reason": item.get(
                "finish_reason", "tool_calls" if item.get("tool_calls") else "stop")}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


ThreadingHTTPServer.daemon_threads = True
ThreadingHTTPServer.request_queue_size = 128
ThreadingHTTPServer(("127.0.0.1", 8741), H).serve_forever()
