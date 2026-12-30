"""Per-component overhead and startup import cost."""
import time, tracemalloc, resource
t0 = time.perf_counter()
from common import *
import patch_llm  # noqa
import agents.research_graph as rg
print(f"import agents.research_graph: {time.perf_counter()-t0:.2f}s")
from config.llm import make_config, build_chat_model
import mcp_server.mcp_client as mc

def bench(label, fn, n=20):
    fn()
    t = time.perf_counter(); c = time.process_time()
    for _ in range(n):
        fn()
    print(f"{label:45s} {(time.perf_counter()-t)/n*1000:7.1f} ms wall  {(time.process_time()-c)/n*1000:7.1f} ms cpu")

cfg = make_config("openrouter", "m", "sk-user-key-000000000000")
bench("build_research_graph()", rg.build_research_graph)
bench("build_chat_model()", lambda: build_chat_model(cfg))
bench("local mcp call (format_citation, no network)", lambda: mc._call_local_mcp_tool(
    "format_citation", {"title": "t", "authors": ["A B"], "year": "2026", "url": "u"}), 50)
mode()
bench("run_research, instant fake LLM, no tools", lambda: rg.run_research("x", llm_config=cfg))
