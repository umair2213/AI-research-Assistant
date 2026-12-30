import sys
from common import *
try:
    import patch_llm  # noqa
    import agents.research_graph as rg
except Exception as exc:
    print(f"  STARTUP crash: {type(exc).__name__}: {str(exc)[:110]}"); sys.exit(0)
reset()
mode(reporter_tools=True, researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag=E"}}])
try:
    f = rg.run_research("env-test"); r = "run OK report_chars=%d" % len(f["report"])
    tool = [str(m.content)[:100] for m in f["messages"] if getattr(m, "name", "") == "rag_retriever"]
    if tool and "Error" in tool[0]:
        r += " | rag_retriever returned: " + tool[0].replace("\n", " ")
except Exception as exc:
    r = f"RUN failed: {type(exc).__name__}: {str(exc)[:110]}"
n = sum(1 for x in reqlog() if x["kind"] == "chat")
print(f"  {r}  [LLM calls made: {n}]")
