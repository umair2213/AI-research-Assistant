"""Repeated runs in one process: time, RSS, threads, fds, store growth. usage: soak.py RUNS"""
import os, shutil, sys, threading, time, gc, subprocess, collections
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
from rag.retriever import get_vector_store

RUNS = int(sys.argv[1])
shutil.rmtree("chroma_db", ignore_errors=True)

def stats():
    rss = int([l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1]) / 1024
    socks = sum(1 for f in os.listdir("/proc/self/fd")
                if os.path.exists(f"/proc/self/fd/{f}") is False or "socket" in os.readlink(f"/proc/self/fd/{f}"))
    return rss, threading.active_count(), len(os.listdir("/proc/self/fd")), socks

def du(p):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(p) for f in fs) / 1e6

cfg = make_config("openrouter", "m", "sk-user-key-000000000000")
mode(dim=1536, reporter_tools=True, researcher_tools=[
    {"name": "web_scraper", "args": {"url": FAKE + "/page?kb=8&tag=SAMEPAGE"}},
    {"name": "format_citation_mcp", "args": {"paper_json": '{"title":"t","authors":["A B"],"year":"2026","url":"u"}'}},
])
print("run | secs | rss_MB | threads | fds | socket_fds | chroma_chunks | chroma_MB")
print("base", "-", *[f"{v:.0f}" for v in stats()])
times = []
for i in range(1, RUNS + 1):
    t = time.perf_counter()
    final = rg.run_research(f"soak-{i}", llm_config=cfg)
    times.append(time.perf_counter() - t)
    if i in (1, 2, 5, 10, 25, 50, 100, 150, 200):
        store = get_vector_store()
        rag = [str(m.content) for m in final["messages"] if getattr(m, "name", "") == "rag_retriever"][0]
        parts = [p.split("]\n", 1)[1] for p in rag.split("\n\n---\n\n")]
        rss, th, fd, so = stats()
        print(f"{i:4d} | {times[-1]:.2f} | {rss:.0f} | {th} | {fd} | {so} | "
              f"{store._collection.count()} | {du('chroma_db'):.1f} | top8 distinct texts={len(set(parts))}/{len(parts)}")
gc.collect()
print("after gc:", *[f"{v:.0f}" for v in stats()])
print(f"median run first10={sorted(times[:10])[5]:.3f}s last10={sorted(times[-10:])[5]:.3f}s")
