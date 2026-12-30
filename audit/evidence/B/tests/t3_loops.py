"""Loop termination, recursion budget, parallel tool calls, history growth."""
import time, tempfile, collections
from common import *
from config import settings
from agents.research_graph import run_research
import rag.retriever as R

def fresh_store():
    settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_"); R._vector_stores.clear()

CHEAP = {"tool_calls": [{"name": "format_citation_mcp", "args": {"paper_json": "x"}}]}

def go(sc, label):
    fresh_store(); script(sc); ev = []
    t = time.time()
    try:
        s = run_research("loop topic", status_callback=ev.append)
        out = f"OK report={s['report'][:50]!r}"
    except Exception as e:
        out = f"{type(e).__name__}: {str(e)[:170]}"
    print(f"[{label}] {out}\n   LLM requests={roles()} tool_events={sum(e['type']=='tool_call' for e in ev)} secs={time.time()-t:.1f}")
    return out

print("== A. researcher never stops calling a tool ==")
go({"researcher": [dict(CHEAP, loop=True)]}, "researcher-loop")
print("== B. reporter never stops calling a tool ==")
go({"reporter": [{"tool_calls": [{"name": "rag_retriever", "args": {"query": "q"}}], "loop": True}]}, "reporter-loop")

print("== C. recursion budget: R research tool rounds + Q reporter tool rounds ==")
for r, q in [(8,4),(16,4),(18,4),(19,4),(20,2),(21,0),(22,0),(23,0)]:
    go({"researcher": [CHEAP]*r, "reporter": [{"tool_calls": [{"name": "rag_retriever", "args": {"query": "q"}}]}]*q}, f"R={r} Q={q}")

print("== D. one response with 100 parallel tool calls ==")
go({"researcher": [{"tool_calls": [{"name": "text_summarizer", "args": {"text": f"t{i}"}} for i in range(100)]}]}, "100-parallel")

print("== E. history growth: 8 research rounds, each tool result 8000 chars ==")
go({"researcher": [{"tool_calls": [{"name": "text_summarizer", "args": {"text": "t"}}]}]*8,
    "summarizer": [{"content": ("lorem ipsum " * 667), "loop": True}],
    "reporter": [{"tool_calls": [{"name": "rag_retriever", "args": {"query": "q"}}]}]*4}, "growth")
tot = 0
for i, r in enumerate(x for x in chat_reqs() if x["role"] != "summarizer"):
    tot += r["chars"]; print(f"   #{i:2d} {r['role']:10} request_chars={r['chars']:7d} messages={len(r['body']['messages'])}")
print("   total input chars over the run:", tot)
