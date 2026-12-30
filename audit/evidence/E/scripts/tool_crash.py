"""Does one failing tool call abort the whole run? (no network: all tools are local or point at loopback)"""
import shutil, sys, os
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
cfg = make_config("openrouter", "m", "sk-user-key-000000000000")

def trial(label, researcher_tools, setup=None, teardown=None):
    reset(); mode(researcher_tools=researcher_tools)
    if setup: setup()
    try:
        f = rg.run_research("t", llm_config=cfg)
        msgs = [str(m.content)[:90] for m in f["messages"] if m.type == "tool"]
        r = f"run OK; tool said: {msgs}"
    except Exception as exc:
        r = f"WHOLE RUN ABORTED: {type(exc).__name__}: {str(exc)[:90]}"
    finally:
        if teardown: teardown()
    print(f"{label}: {r}  [llm calls={sum(1 for x in reqlog() if x['kind']=='chat')}]")

save = lambda topic: [{"name": "save_report", "args": {"content": "# r", "topic": topic}}]
trial("save_report topic='LangGraph agents'", save("LangGraph agents"))
trial("save_report topic='CI/CD pipelines'", save("CI/CD pipelines"))
trial("tool call with a missing argument", [{"name": "save_report", "args": {"content": "# r"}}])
trial("unknown tool name", [{"name": "no_such_tool", "args": {}}])
def block(): 
    shutil.rmtree("output", ignore_errors=True); open("output", "w").close()
trial("output/ not writable (disk/permission)", save("plain"), block, lambda: os.remove("output"))
