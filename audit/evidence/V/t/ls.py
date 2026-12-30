import os,sys,time,threading,gzip,logging
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
got=[]
class H(BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_GET(s):
        s.send_response(200); s.send_header("Content-Type","application/json"); s.end_headers(); s.wfile.write(b"{}")
    def do_POST(s):
        d=s.rfile.read(int(s.headers.get("Content-Length",0)))
        for dec in ("gzip","zstd"):
            try:
                if dec=="gzip": d=gzip.decompress(d)
                else:
                    import zstandard,io; d=zstandard.ZstdDecompressor().stream_reader(io.BytesIO(d)).read()
            except Exception: pass
        got.append(d); s.do_GET()
srv=ThreadingHTTPServer(("127.0.0.1",8695),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
os.environ.pop("LANGCHAIN_TRACING_V2",None); os.environ.pop("LANGCHAIN_API_KEY",None)
os.environ.update(LANGSMITH_TRACING="true",LANGSMITH_API_KEY="lsv2_fake_000",LANGSMITH_ENDPOINT="http://127.0.0.1:8695")
import c3 as c, io
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
h=io.StringIO()
import main
from config.llm import make_config
c.ctl()
main.run_research("LS-CANARY-TOPIC",llm_config=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001"))
from langchain_core.tracers.langchain import wait_for_all_tracers; wait_for_all_tracers(); time.sleep(3)
b=b"".join(got); print("bytes",len(b),"topic sent",b"LS-CANARY-TOPIC" in b,"llm key sent",b"alice0000001" in b)
