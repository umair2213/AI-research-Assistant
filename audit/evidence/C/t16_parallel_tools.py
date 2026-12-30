"""One run, fresh process: the model issues two rag_retriever calls in the same turn (ToolNode runs them in parallel)."""
import logging; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config.llm import make_config
from agents.research_graph import run_research
common.reset()
common.ctl(script=[{"content": "ok"}, {"tool_calls": [{"name": "rag_retriever", "args": {"query": "overview"}},
                                                      {"name": "rag_retriever", "args": {"query": "details"}}]},
                   {"content": "done"}, {"content": "# report"}])
try:
    run_research("t", llm_config=make_config("openrouter", "", "sk-FAKE-one-000000000")); print("OK")
except BaseException as e:
    print("RUN ABORTED", type(e).__name__, str(e)[:90])
