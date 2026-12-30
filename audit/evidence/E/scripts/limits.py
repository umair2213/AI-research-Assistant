"""Looping agent (recursion limit), oversized page memory, slow-drip page."""
import time, shutil, sys, resource, collections
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
from tools.custom_tools import WebScraperTool
cfg = make_config("openrouter", "m", "sk-user-key-000000000000")
what = sys.argv[1]
if what == "loop":
    reset()
    mode(loop_tools=True, researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=8&tag=LOOP"}}])
    events = []
    t = time.perf_counter()
    try:
        rg.run_research("x", status_callback=events.append, llm_config=cfg); r = "ok"
    except Exception as exc:
        r = f"{type(exc).__name__}: {str(exc)[:150]}"
    chats = [x for x in reqlog() if x["kind"] == "chat"]
    print("result:", r)
    print(f"LLM calls={len(chats)} total_prompt_chars={sum(x['chars'] for x in chats):,} "
          f"largest_prompt_chars={max(x['chars'] for x in chats):,} secs={time.perf_counter()-t:.1f} "
          f"embed_calls={sum(1 for x in reqlog() if x['kind']=='embed')}")
elif what == "bigpage":
    mb = int(sys.argv[2])
    WebScraperTool()._run(FAKE + "/page?kb=1&tag=w")
    base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    t = time.perf_counter()
    out = WebScraperTool()._run(FAKE + f"/page?kb={mb*1024}&tag=BIG")
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"page={mb} MB -> returned {len(out)} chars, {time.perf_counter()-t:.1f}s, peak RSS +{peak-base:.0f} MB")
elif what == "drip":
    t = time.perf_counter()
    out = WebScraperTool()._run(FAKE + "/drip?n=12&gap=4")
    print(f"'10s timeout' fetch took {time.perf_counter()-t:.1f}s, returned {out[:40]!r}")
