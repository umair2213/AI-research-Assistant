"""Print full traceback of rag_builder failures. usage: trace_chroma.py N stagger [fresh|keep]"""
import sys, threading, time, shutil, traceback, collections, os
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg

N, STAGGER = int(sys.argv[1]), float(sys.argv[2])
if (sys.argv[3] if len(sys.argv) > 3 else "fresh") == "fresh":
    shutil.rmtree("chroma_db", ignore_errors=True)
reset()
mode(delay=0.5, researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag={topic}"}}])
out = {}
def worker(i):
    try:
        rg.run_research(f"TOPIC{i}", llm_config=make_config("openrouter", "m", f"sk-user{i}-key-000000000000"))
        out[i] = "ok"
    except Exception as exc:
        out[i] = f"{type(exc).__name__}: {str(exc)[:120]}"
        if os.environ.get("TB"):
            traceback.print_exc()
ts = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
for t in ts:
    t.start(); time.sleep(STAGGER)
for t in ts:
    t.join()
print(f"N={N} stagger={STAGGER}:", dict(sorted(out.items())))
