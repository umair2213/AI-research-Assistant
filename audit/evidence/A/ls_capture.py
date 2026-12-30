import json, gzip, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
OUT=open("ls_capture.bin","ab")
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _r(self,o):
        d=json.dumps(o).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(d))); self.end_headers(); self.wfile.write(d)
    def do_GET(self): self._r({"version":"0","instance_flags":{}, "batch_ingest_config":{}})
    def do_POST(self):
        b=self.rfile.read(int(self.headers.get("Content-Length",0))); enc=self.headers.get("Content-Encoding","")
        if enc=="zstd":
            import zstandard, io; b=zstandard.ZstdDecompressor().stream_reader(io.BytesIO(b)).read()
        elif enc=="gzip": b=gzip.decompress(b)
        OUT.write(("\n#### "+self.path+" enc="+enc+"\n").encode()+b); OUT.flush(); self._r({})
    do_PATCH=do_POST
ThreadingHTTPServer(("127.0.0.1",8634),H).serve_forever()
