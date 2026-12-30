"""Failures at each stage: does the run survive, what is lost, how many attempts, what gets indexed."""
import tempfile, time, sys
from unittest import mock
from common import *
from config import settings
from agents.research_graph import run_research
import rag.retriever as R

def fresh():
    d = tempfile.mkdtemp(prefix="chroma_"); settings.__class__.CHROMA_PERSIST_DIR = d; R._vector_stores.clear(); return d

def go(sc, label, topic="solar panels", keep=False):
    if not keep: fresh()
    script(sc); ev = []; t = time.time()
    try:
        s = run_research(topic, status_callback=ev.append)
        print(f"[{label}]\n   OK report={s['report'][:60]!r} requests={roles()} secs={time.time()-t:.1f}"); return s
    except Exception as e:
        print(f"[{label}]\n   RUN FAILED {type(e).__name__}: {str(e)[:150]}\n   requests={roles()} secs={time.time()-t:.1f}")

LONG = "Supervisor paragraph: research should begin. " * 8
call = lambda n, **a: {"tool_calls": [{"name": n, "args": a}]}

go({"reporter": [{"status": 429, "loop": True}], "researcher": [call("format_citation_mcp", paper_json="x")]}, "F1 429 starts at reporter (research already done)")
go({"embeddings": [{"status": 429, "loop": True}], "supervisor": [{"content": LONG}]}, "F2 embeddings 429 at rag_builder")
go({"embeddings": [{"status": 401, "loop": True}], "supervisor": [{"content": LONG}]}, "F3 embeddings 401 at rag_builder")
go({"researcher": [call("text_summarizer", text="abc")], "summarizer": [{"status": 400, "loop": True}]}, "F4 summarizer tool LLM call fails")

import wikipedia, requests
with mock.patch("wikipedia.search", side_effect=requests.exceptions.ConnectionError("wikipedia unreachable")):
    go({"researcher": [call("wikipedia", query="solar")]}, "F5 Wikipedia unreachable (simulated)")
with mock.patch("builtins.open", side_effect=PermissionError("[Errno 13] Permission denied: './output/x.md'")) if False else mock.patch("tools.custom_tools.os.makedirs", side_effect=PermissionError("output dir not writable")):
    go({"reporter": [call("save_report", content="# r", topic="t")]}, "F6 output directory not writable (simulated)")

# all research tools fail -> report still produced?
s = go({"researcher": [{"tool_calls": [
            {"name": "web_scraper", "args": {"url": "http://127.0.0.1:1/a"}},
            {"name": "arxiv_search_mcp", "args": {"query": "x"}},
            {"name": "brave_search_remote_mcp", "args": {"query": "x"}}]}],
        "reporter": [{"content": "# Report\n\n## References\n- https://made-up.example/paper"}]},
       "F7 every research tool fails") if not mock.patch("urllib.request.urlopen") is None else None
if s:
    print("   tool results:", [m.content[:60] for m in s["messages"] if m.type == "tool"])

# what rag_builder indexes
d = fresh()
s = go({"supervisor": [{"content": LONG}], "researcher": [{"content": "My own unsupported claim: panels are 99% efficient. " * 6}],
        "reporter": [call("rag_retriever", query="efficiency"), {"content": "done"}]}, "F8 what gets indexed when no tool was called", keep=True)
if s:
    tm = [m for m in s["messages"] if m.type == "tool"]
    print("   rag_retriever returned:", tm[-1].content[:330].replace("\n", " | "))
# stale content from the previous topic
s = go({"reporter": [call("rag_retriever", query="efficiency"), {"content": "done"}]}, "F9 next run, different topic, same store", topic="medieval history", keep=True)
if s:
    tm = [m for m in s["messages"] if m.type == "tool"]
    print("   rag_retriever returned:", tm[-1].content[:250].replace("\n", " | "))
