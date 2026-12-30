"""LLM endpoint that accepts the request and does not answer: how long does run_research wait?"""
import threading, time, sys
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg

mode(delay=660)
done = threading.Event(); out = {}
def w():
    t = time.time()
    try:
        rg.run_research("hang", llm_config=make_config("openrouter", "m", "sk-user-key-000000000000")); out["r"] = "ok"
    except Exception as exc:
        out["r"] = type(exc).__name__
    out["t"] = time.time() - t; done.set()
threading.Thread(target=w, daemon=True).start()
time.sleep(3); mode()   # other tests get normal behaviour again
start = time.time() - 3
for mark in (60, 300, 620):
    done.wait(max(0, mark - (time.time() - start)))
    print(f"t={time.time()-start:.0f}s finished={done.is_set()}", flush=True)
done.wait(120)
print("result:", out, flush=True)
