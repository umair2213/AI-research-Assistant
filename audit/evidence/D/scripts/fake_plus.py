"""harness/fake_llm.py plus a few GET pages for link-fetch tests (same loopback port)."""
import sys, time
from http.server import ThreadingHTTPServer
sys.path.insert(0, "/tmp/claude-1000/s/196745769850/scratchpad/harness")
import fake_llm

class H(fake_llm.Handler):
    def do_GET(self):
        if self.path == "/_log":
            return self._send(200, fake_llm.LOG)
        pages = {"/page": "PAGEMARKER-OK the article says 42.", "/wiki/Foo_(bar)": "PAGEMARKER-PAREN correct page."}
        if self.path in pages:
            data = f"<html><body><p>{pages[self.path]}</p></body></html>".encode()
            self.send_response(200); self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            return
        with fake_llm.LOCK:
            fake_llm.LOG.append({"path": "GET " + self.path, "t": time.time()})
        self._send(404, {"error": "not found"})

ThreadingHTTPServer(("127.0.0.1", 8761), H).serve_forever()
