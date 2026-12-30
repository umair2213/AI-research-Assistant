"""C-10/11/12: concurrent _save_sessions, lone surrogates, disk-full, file growth."""
import json, os, sys, threading, time, multiprocessing as mp, resource, signal, logging
logging.disable(logging.CRITICAL)
import common
common.load_app()
import main
from pathlib import Path
main.SESSIONS_FILE = Path(common.DATA) / "sessions" / "history.json"
H = main.SESSIONS_FILE

def entry(tag, size=20000): return {"topic": tag, "report": tag[0] * size, "log": [], "chat": [], "versions": []}

# count lost renames by instrumenting Path.replace (the app swallows the OSError)
lost = []
_orig = Path.replace
def counting(self, t):
    try: return _orig(self, t)
    except OSError as e:
        lost.append(type(e).__name__); raise
Path.replace = counting

def writer(tag, n, size):
    for _ in range(n): main._save_sessions([entry(tag, size) for _ in range(20)])

def proc(tag, n, size, q):
    lost.clear(); writer(tag, n, size); q.put(len(lost))

def reader(stop, res):
    while not stop.is_set():
        try: raw = H.read_text()
        except OSError: continue
        res["reads"] += 1
        try: json.loads(raw)
        except ValueError: res["corrupt"] += 1

for kind in ("threads", "processes"):
    main._save_sessions([entry("seed")])
    stop = threading.Event(); res = {"reads": 0, "corrupt": 0}; lost.clear()
    r = threading.Thread(target=reader, args=(stop, res))
    if kind == "threads":
        ws = [threading.Thread(target=writer, args=(t, 150, 20000 + 7000 * i)) for i, t in enumerate("abcd")]
        r.start(); [w.start() for w in ws]; [w.join() for w in ws]; nlost = len(lost)
    else:
        ctx = mp.get_context("fork"); q = ctx.Queue()
        ws = [ctx.Process(target=proc, args=(t, 150, 20000 + 7000 * i, q)) for i, t in enumerate("abcd")]
        [w.start() for w in ws]; r.start(); nlost = sum(q.get() for _ in ws); [w.join() for w in ws]
    stop.set(); r.join()
    print(f"4 concurrent {kind}: saves=600 silently_failed={nlost} observer_reads={res['reads']} "
          f"observer_saw_invalid_json={res['corrupt']} loadable_after={len(main._load_sessions())}")
Path.replace = _orig

print("\n-- lone surrogate (LLM/JSON can produce it) --")
good = [entry("keep me")]; main._save_sessions(good)
try:
    main._save_sessions(good + [{"topic": "t", "report": "bad \ud800 char"}]); print("saved")
except Exception as e:
    print("raised", type(e).__name__, "(not OSError, so not caught). old file intact:", [d["topic"] for d in main._load_sessions()],
          "leftover:", sorted(os.listdir(H.parent)))

print("\n-- disk full / size limit --")
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (50_000, hard))
main._save_sessions([entry("big", 200_000)])
resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
print("original preserved:", [d["topic"] for d in main._load_sessions()], {p.name: p.stat().st_size for p in H.parent.iterdir()})

print("\n-- growth: 50 chats x (report + 20 undo versions), report=8192 output tokens ~ 32 KB --")
rep = "w " * 16000
hist = [{"topic": f"t{i}", "report": rep, "versions": [rep] * 20, "chat": [], "log": []} for i in range(50)]
t = time.time(); main._save_sessions(hist); w = time.time() - t
t = time.time(); main._load_sessions(); r = time.time() - t
print(f"history.json = {H.stat().st_size/1e6:.1f} MB, one save {w*1000:.0f} ms, one load {r*1000:.0f} ms; rewritten in full on every edit/undo")
print("file mode:", oct(H.stat().st_mode & 0o777))
