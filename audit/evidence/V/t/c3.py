import os,sys,json,tempfile,urllib.request,logging
sys.path.insert(0,os.environ["V"]+"/t/app3"); os.environ.setdefault("CHROMA_PERSIST_DIR","")
os.environ["CHROMA_PERSIST_DIR"]=os.environ.get("VCHROMA") or tempfile.mkdtemp(dir=os.environ["V"]+"/t")
def ctl(rules=None,bad=()): urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8793/ctl",json.dumps({"rules":rules or {},"bad":list(bad)}).encode()),timeout=5).read()
def log(): return json.load(urllib.request.urlopen("http://127.0.0.1:8793/log"))
