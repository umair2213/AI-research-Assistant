import c3 as c,os,json,threading,logging,pathlib; logging.disable(50)
import main
d=pathlib.Path(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t")); main.SESSIONS_FILE=d/"history.json"
e=[{"topic":"t%d"%i,"report":"r"*20000} for i in range(10)]
main._save_sessions(e); raw=main.SESSIONS_FILE.read_text(); main.SESSIONS_FILE.write_text(raw[:-20]); print("truncated loads",len(main._load_sessions()))
main._save_sessions(main._load_sessions()+[e[0]]); print("after next save",len(main._load_sessions()),"files",os.listdir(d))
fail=[0];bad=[0];stop=[False]
import pathlib as P
orig=P.Path.replace
def rep(self,t):
    try: return orig(self,t)
    except OSError: fail[0]+=1; raise
P.Path.replace=rep
def w():
    for i in range(100): main._save_sessions(e)
def r():
    while not stop[0]:
        try: json.loads(main.SESSIONS_FILE.read_text())
        except ValueError: bad[0]+=1
ts=[threading.Thread(target=w) for _ in range(4)]; o=threading.Thread(target=r); o.start(); [t.start() for t in ts]; [t.join() for t in ts]; stop[0]=True; o.join()
print("4 threads x100: failed saves",fail[0],"invalid reads",bad[0])
