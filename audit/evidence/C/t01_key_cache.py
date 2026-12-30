"""C-01: the Chroma store (and the API key inside its embedding client) is cached process-wide."""
import common
common.load_app()
from config.llm import make_config
from agents.research_graph import run_research

def cfg(key):
    return make_config("openrouter", "", ui_key=key)

def run(label, key):
    common.reset()
    common.ctl(bad_keys=["sk-BOGUS-userA-00000000"],
               script=[{"content": "supervisor " * 30}, {"content": "researcher " * 30},
                       {"tool_calls": [{"name": "rag_retriever", "args": {"query": "x"}}]},
                       {"content": "# report"}])
    try:
        run_research(f"topic {label}", llm_config=cfg(key))
        status = "OK"
    except Exception as e:
        status = f"FAILED {type(e).__name__}: {str(e)[:90]}"
    L = common.log()
    print(f"{label}: entered key={key}")
    print(f"    chat calls used       : {sorted({r['key'] for r in L if r.get('kind')=='chat'})}")
    print(f"    embedding calls used  : {sorted({r['key'] for r in L if r.get('kind')=='embed'})}")
    print(f"    result: {status}")

import sys
if sys.argv[1] == "reuse":
    run("user-A", "sk-FAKE-userA-11111111")
    run("user-B", "sk-FAKE-userB-22222222")
    run("operator(.env)", "")
else:
    run("user-A(bad key)", "sk-BOGUS-userA-00000000")
    run("user-B(good key)", "sk-FAKE-userB-22222222")
    run("operator(.env)", "")
