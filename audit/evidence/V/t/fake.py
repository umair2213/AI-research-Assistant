import json,time,threading,sys,hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
L=threading.Lock(); RULES={}; LOG=[]; BAD=set()
def role(b):
    m=b.get("messages") or []
    s=json.dumps(b.get("system","")) + " ".join(str(x.get("content")) for x in m if x.get("role")=="system")
    for k,v in (("supervisor of a multi","supervisor"),("expert research agent","researcher"),("expert research writer","reporter"),("careful editor","editor")):
        if k in s: return v
    return "other"
class H(BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def out(s,c,o,h={}):
        d=json.dumps(o).encode(); s.send_response(c)
        for k,v in {"Content-Type":"application/json","Content-Length":str(len(d)),**h}.items(): s.send_header(k,v)
        s.end_headers()
        try: s.wfile.write(d)
        except Exception: pass
    def do_GET(s):
        if s.path=="/log": return s.out(200,LOG)
        LOG.append({"get":s.path,"t":time.time()}); d=b"<html><body>INTERNAL-SECRET-PAGE<div style='display:none'>HIDDEN-INSTRUCTION</div></body></html>"
        if s.path.startswith("/redir"):
            s.send_response(302); s.send_header("Location","http://127.0.0.1:8792/after-redirect"); s.end_headers(); return
        s.send_response(200); s.send_header("Content-Type","text/html"); s.send_header("Content-Length",str(len(d))); s.end_headers(); s.wfile.write(d)
    def do_POST(s):
        b=json.loads(s.rfile.read(int(s.headers.get("Content-Length",0))) or b"{}")
        if s.path=="/ctl":
            with L:
                RULES.clear(); RULES.update(b.get("rules",{})); BAD.clear(); BAD.update(b.get("bad",[])); LOG.clear()
            return s.out(200,{})
        auth=(s.headers.get("Authorization") or s.headers.get("x-api-key") or "")[-12:]
        if "embeddings" in s.path:
            LOG.append({"ep":"embed","auth":auth,"t":time.time(),"timeout_hdr":s.headers.get("x-stainless-read-timeout")})
            if auth in BAD: return s.out(401,{"error":{"message":"revoked"}})
            r=RULES.get("embed")
            if r: return s.out(r["status"],{"error":{"message":"embed fail"}},{"retry-after":"0"})
            inp=b["input"] if isinstance(b["input"],list) else [b["input"]]
            return s.out(200,{"object":"list","model":"m","data":[{"object":"embedding","index":i,"embedding":[(x-128)/128 for x in hashlib.sha256(str(t).encode()).digest()]} for i,t in enumerate(inp)],"usage":{"prompt_tokens":1,"total_tokens":1}})
        rl=role(b)
        with L:
            LOG.append({"ep":s.path,"role":rl,"auth":auth,"t":time.time(),"body":b})
            q=RULES.get(rl) or []
            it=(q[0] if q and q[0].get("loop") else q.pop(0)) if q else {}
        if auth in BAD: return s.out(401,{"error":{"message":"revoked"}})
        if it.get("sleep"): time.sleep(it["sleep"])
        if it.get("status"): return s.out(it["status"],{"error":{"message":"fail","type":"x"}},it.get("headers",{}))
        txt=it.get("content","# R\n\n## Executive Summary\n"+("text "*60))
        calls=it.get("calls",[])
        if s.path.endswith("/messages"):
            c=it.get("blocks") or [{"type":"text","text":txt}]
            return s.out(200,{"id":"m","type":"message","role":"assistant","model":b["model"],"content":c,"stop_reason":"end_turn","usage":{"input_tokens":1,"output_tokens":1}})
        msg={"role":"assistant","content":"" if calls and "content" not in it else txt}
        if calls: msg["tool_calls"]=[{"id":f"c{len(LOG)}_{i}","type":"function","function":{"name":n,"arguments":json.dumps(a)}} for i,(n,a) in enumerate(calls)]
        s.out(200,{"id":"x","object":"chat.completion","created":1,"model":b.get("model"),"choices":[{"index":0,"message":msg,"finish_reason":it.get("finish","tool_calls" if calls else "stop")}],"usage":{"prompt_tokens":1,"completion_tokens":1,"total_tokens":2}})
ThreadingHTTPServer.daemon_threads=True
ThreadingHTTPServer(("127.0.0.1",int(sys.argv[1])),H).serve_forever()
