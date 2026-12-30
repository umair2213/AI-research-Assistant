"""Tavily tool: name vs prompt, failure behaviour (https egress is blocked by a dead proxy)."""
import os, logging; logging.disable(logging.CRITICAL)
import common
os.environ["TAVILY_API_KEY"] = "tvly-fake-000000000000"
common.load_app()
from tools.builtin_tools import get_builtin_tools
t = get_builtin_tools()[0]
print("registered name:", t.name)
try: print("unreachable API ->", str(t.invoke({"query": "owls"}))[:200])
except Exception as e: print("unreachable API -> RAISED", type(e).__name__, str(e)[:150])
from agents.research_graph import run_research
from config.llm import make_config
common.reset(); common.ctl(script=[{"content":"ok"}])
run_research("t", llm_config=make_config("openrouter","","sk-FAKE-one-000000000"))
req = [r for r in common.log() if r.get("kind")=="chat"][1]["body"]
names = [x["function"]["name"] for x in req["tools"]]
print("tools bound to researcher:", names)
print("prompt mentions tavily_search_results:", "tavily_search_results" in req["messages"][0]["content"], "| such a tool exists:", "tavily_search_results" in names)
