"""Warm process, N concurrent runs (assumed load profile: 1/4/8 users), 1 s per LLM call, 1536-dim."""
import threading, time, shutil, collections
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
shutil.rmtree("chroma_db", ignore_errors=True)
cfg = make_config("openrouter", "m", "sk-user-key-000000000000")
tools = [{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=8&tag={topic}"}}]
mode(dim=1536, researcher_tools=tools, reporter_tools=True)
rg.run_research("warm", llm_config=cfg)
def rss():
    return int([l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1]) / 1024
for n in (1, 4, 8, 16):
    mode(delay=1.0, dim=1536, researcher_tools=tools, reporter_tools=True)
    errs, durs, peak, stop = collections.Counter(), [], [rss(), threading.active_count()], threading.Event()
    def sample():
        while not stop.is_set():
            peak[0] = max(peak[0], rss()); peak[1] = max(peak[1], threading.active_count()); time.sleep(0.05)
    def w(i):
        t = time.perf_counter()
        try:
            rg.run_research(f"load-{n}-{i}", llm_config=cfg); durs.append(time.perf_counter() - t)
        except Exception as exc:
            errs[type(exc).__name__ + ": " + str(exc)[:60]] += 1
    s = threading.Thread(target=sample); s.start()
    t0, c0 = time.perf_counter(), time.process_time()
    ts = [threading.Thread(target=w, args=(i,)) for i in range(n)]
    [t.start() for t in ts]; [t.join() for t in ts]
    wall, cpu = time.perf_counter() - t0, time.process_time() - c0
    stop.set(); s.join()
    durs.sort()
    print(f"N={n:2d} ok={len(durs):2d} errors={dict(errs)} wall={wall:.1f}s per-run median={durs[len(durs)//2]:.1f}s max={durs[-1]:.1f}s cpu={cpu:.1f}s peakRSS={peak[0]:.0f}MB peakThreads={peak[1]}")
