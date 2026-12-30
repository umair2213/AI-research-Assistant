"""rag_retriever / text_summarizer exceptions inside ToolNode abort the run; no-timeout check against a hung embedder."""
import time, common
common.load_app()
from config.llm import make_config
from agents.research_graph import run_research
cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")
for label, script, ctl in [
  ("embedding 500 when researcher calls rag_retriever", [{"content":"ok"},{"tool_calls":[{"name":"rag_retriever","args":{"query":"x"}}]}], {"embed_status":500}),
  ("LLM 400 inside text_summarizer tool", [{"content":"ok"},{"tool_calls":[{"name":"text_summarizer","args":{"text":"abc"}}]}]+[{"status":400}]*5, {}),
]:
    common.reset(); common.ctl(script=script, **ctl)
    t=time.time()
    try:
        run_research("t", llm_config=cfg); print(label, "-> OK")
    except Exception as e:
        print(label, "-> RUN ABORTED", type(e).__name__, str(e)[:80], f"{time.time()-t:.1f}s")
