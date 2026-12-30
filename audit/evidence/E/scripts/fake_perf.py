"""Stateless fake OpenAI chat+embeddings server for load/isolation tests (loopback only).

Replies depend only on the request, so concurrent runs cannot consume each other's answers.
POST /_mode {json}  set options      GET /_log  request log      POST /_reset  clear
GET /page?kb=N&tag=x  HTML page      GET /drip?n=N&gap=S  slow-drip page
Options: delay(s), dim, researcher_tools(list of tool_calls), reporter_tools(bool),
         loop_tools(bool), reject_keys(list), chat_status(int), embed_status(int)
"""
import argparse, hashlib, json, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LOCK = threading.Lock()
DEFAULT_MODE = {"delay": 0, "dim": 64, "researcher_tools": [], "reporter_tools": False,
                "loop_tools": False, "reject_keys": [], "chat_status": 0, "embed_status": 0}
MODE = dict(DEFAULT_MODE)
LOG = []


def embed(text, dim):
    h = hashlib.sha256(str(text).encode()).digest()
    return [round((h[i % 32] - 128 + (i // 32)) / 200, 4) for i in range(dim)]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype="application/json", headers=None):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/_log":
            return self._send(200, LOG)
        if u.path == "/page":
            kb, tag = int(q.get("kb", 8)), q.get("tag", "t")
            para = "<p>{} paragraph {:07d}: research content about agents, retrieval and evaluation. </p>\n"
            n = kb * 1024 // len(para.format(tag, 0)) + 1
            body = ("<html><body>" + "".join(para.format(tag, i) for i in range(n)) + "</body></html>").encode()
            return self._send(200, body, "text/html")
        if u.path == "/drip":
            n, gap = int(q.get("n", 10)), float(q.get("gap", 3))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(n))
            self.end_headers()
            try:
                for _ in range(n):
                    self.wfile.write(b"a")
                    self.wfile.flush()
                    time.sleep(gap)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        self._send(404, {"error": "nf"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
        if self.path == "/_mode":
            with LOCK:
                MODE.clear(); MODE.update(DEFAULT_MODE); MODE.update(body)
            return self._send(200, {"ok": True})
        if self.path == "/_reset":
            with LOCK:
                LOG.clear(); MODE.clear(); MODE.update(DEFAULT_MODE)
            return self._send(200, {"ok": True})
        mode = dict(MODE)
        key = self.headers.get("Authorization", "").removeprefix("Bearer ")
        err = {"error": {"message": "fake error", "type": "fake"}}
        if self.path.endswith("/embeddings"):
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            with LOCK:
                LOG.append({"kind": "embed", "key": key, "n": len(inputs), "t": time.time()})
            if key in mode["reject_keys"]:
                return self._send(401, err)
            if mode["embed_status"]:
                return self._send(mode["embed_status"], err, headers={"retry-after": "0"})
            return self._send(200, {"object": "list", "model": body.get("model"), "data": [
                {"object": "embedding", "index": i, "embedding": embed(t, mode["dim"])}
                for i, t in enumerate(inputs)], "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        if not self.path.endswith("/chat/completions"):
            return self._send(404, err)
        msgs = body["messages"]
        system = str(msgs[0].get("content", ""))
        m = re.search(r"(?:Current research topic:|\*\*Topic:\*\*) (.+)", system)
        topic = m.group(1).strip() if m else "-"
        node = ("supervisor" if "You are the supervisor" in system else
                "researcher" if "expert research agent" in system else
                "reporter" if "expert research writer" in system else
                "editor" if "careful editor" in system else "other")
        chars = sum(len(json.dumps(x)) for x in msgs)
        with LOCK:
            LOG.append({"kind": "chat", "key": key, "node": node, "topic": topic,
                        "model": body.get("model"), "chars": chars, "n_msgs": len(msgs), "t": time.time()})
            n = len(LOG)
        if mode["delay"]:
            time.sleep(mode["delay"])
        if key in mode["reject_keys"]:
            return self._send(401, err)
        if mode["chat_status"]:
            return self._send(mode["chat_status"], err, headers={"retry-after": "0"})
        has_tool_result = any(x.get("role") == "tool" for x in msgs)
        calls = []
        if node == "researcher" and mode["researcher_tools"] and (mode["loop_tools"] or not has_tool_result):
            calls = mode["researcher_tools"]
        elif node == "reporter" and mode["reporter_tools"]:
            own = sum(1 for x in msgs for c in (x.get("tool_calls") or [])
                      if c["function"]["name"] == "rag_retriever")
            if not own:
                calls = [{"name": "rag_retriever", "args": {"query": topic}}]
        content = {"supervisor": f"Proceed with {topic}.",
                   "editor": "<summary>ok</summary><report># edited</report>"}.get(
            node, f"# {topic} Research Report\n\n## Executive Summary\nFake report for {topic}.")
        msg = {"role": "assistant", "content": content}
        if calls:
            msg["content"] = ""
            msg["tool_calls"] = [{"id": f"call_{n}_{i}", "type": "function", "function": {
                "name": c["name"], "arguments": json.dumps(c.get("args", {})).replace("{topic}", topic)}}
                for i, c in enumerate(calls)]
        self._send(200, {"id": f"f{n}", "object": "chat.completion", "created": int(time.time()),
                         "model": body.get("model"), "choices": [{"index": 0, "message": msg,
                         "finish_reason": "tool_calls" if calls else "stop"}],
                         "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8721)
    ThreadingHTTPServer.request_queue_size = 128
    ThreadingHTTPServer(("127.0.0.1", ap.parse_args().port), Handler).serve_forever()
