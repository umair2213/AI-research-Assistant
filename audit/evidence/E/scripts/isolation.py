"""N simultaneous research runs in one process (one thread each, like main.py's _worker).
usage: isolation.py [N] [stagger_seconds]"""
import logging, re, sys, threading, time, collections, shutil, os
from common import *
import patch_llm  # noqa
from config.llm import make_config
from agents.research_graph import run_research

N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
STAGGER = float(sys.argv[2]) if len(sys.argv) > 2 else 0.1
shutil.rmtree("chroma_db", ignore_errors=True)
reset()
mode(delay=0.5, reporter_tools=True, researcher_tools=[
    {"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag={topic}"}}])

results = {}
def worker(i):
    topic = f"TOPIC{i}"
    events = []
    cfg = make_config("openrouter", f"model-of-user{i}", f"sk-user{i}-key-000000000000")
    try:
        final = run_research(topic, status_callback=events.append, llm_config=cfg)
        err = None
    except Exception as exc:
        final, err = {}, repr(exc)[:200]
    results[i] = (events, final, err)

ts = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
for t in ts:
    t.start(); time.sleep(STAGGER)
for t in ts:
    t.join()

log = reqlog()
print(f"--- {N} concurrent runs, stagger {STAGGER}s ---")
for i in range(N):
    events, final, err = results[i]
    me = f"TOPIC{i}"
    seen = collections.Counter(m for e in events for m in re.findall(r"TOPIC\d+", e.get("message", "")))
    types = collections.Counter(e["type"] for e in events)
    rag = " ".join(str(m.content) for m in final.get("messages", []) if getattr(m, "name", "") == "rag_retriever")
    foreign = collections.Counter(t for t in re.findall(r"TOPIC\d+", rag) if t != me)
    keys = {r["key"][3:8] for r in log if r["kind"] == "chat" and r["topic"] == me}
    models = {r["model"] for r in log if r["kind"] == "chat" and r["topic"] == me}
    print(f"run{i}: events={len(events):3d} start={types['start']} complete={types['complete']} "
          f"topics_in_my_events={dict(seen)} err={err}")
    print(f"       chat keys={sorted(keys)} models={sorted(models)} report_ok={me in final.get('report','')} "
          f"foreign_chunk_mentions_in_my_RAG={sum(foreign.values())} from={sorted(foreign)}")
print("embedding requests by key:", dict(collections.Counter(r["key"][3:8] for r in log if r["kind"] == "embed")))
