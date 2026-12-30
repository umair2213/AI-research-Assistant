"""After a cold-start collision, do later runs in the same process work? Plus cold/warm init timing."""
import threading, time, shutil, sys
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
import rag.retriever as rr

shutil.rmtree("chroma_db", ignore_errors=True)
reset()
mode(delay=0.5, researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag={topic}"}}])

def one(label):
    try:
        rg.run_research(label, llm_config=make_config("openrouter", "m", "sk-user-key-000000000000"))
        return "ok"
    except Exception as exc:
        return f"{type(exc).__name__}: {str(exc)[:90]}"

if sys.argv[1] == "after":
    out = {}
    ts = [threading.Thread(target=lambda i=i: out.__setitem__(i, one(f"C{i}"))) for i in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print("concurrent cold pair:", out)
    print("cached stores after collision:", list(rr._vector_stores))
    for n in range(5):
        print(f"later sequential run {n}:", one(f"L{n}"))
else:
    real = rr.Chroma
    def timed(*a, **k):
        t = time.perf_counter(); s = real(*a, **k)
        print(f"Chroma() constructor cold: {time.perf_counter()-t:.2f}s"); return s
    rr.Chroma = timed
    print(one("T0"))
