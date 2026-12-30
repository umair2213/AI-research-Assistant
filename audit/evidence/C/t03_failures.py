"""C-05/06: one failing store/tool call aborts the whole run; completed research is lost."""
import os, shutil, sys, time
import common
common.load_app()
from config.llm import make_config, build_embeddings, use_config
from agents.research_graph import run_research

cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")
LONG = "Gathered research text about the topic with many details. " * 8

def run(label, researcher_calls=None, reporter_calls=None, **ctl):
    common.reset()
    script = [{"content": "ok"}]
    if researcher_calls:
        script.append({"tool_calls": researcher_calls})
    script.append({"content": LONG})
    if reporter_calls:
        script.append({"tool_calls": reporter_calls})
    script.append({"content": "# report"})
    common.ctl(script=script, **ctl)
    t = time.time()
    try:
        st = run_research("some topic", llm_config=cfg)
        res = f"OK report={st['report']!r}"
    except BaseException as e:
        res = f"RUN ABORTED {type(e).__name__}: {str(e)[:110]}"
    L = common.log()
    print(f"{label}\n    -> {res}\n       chat calls={sum(r.get('kind')=='chat' for r in L)} "
          f"embed requests={sum(r.get('kind')=='embed' for r in L)} {time.time()-t:.1f}s")

run("control", )
run("embedding service returns 500 at rag_builder", embed_status=500)
run("embedding 500 while reporter calls rag_retriever only", embed_status=0)
run("wikipedia returns 503 (researcher tool)", researcher_calls=[{"name": "wikipedia", "args": {"query": "owls"}}], wiki="503")
run("save_report, topic contains '/'", reporter_calls=[{"name": "save_report", "args": {"content": "# r", "topic": "TCP/IP congestion control"}}])
os.makedirs("./output_blocker", exist_ok=True)
shutil.rmtree("./output", ignore_errors=True); open("./output", "w").write("not a directory")
run("save_report, ./output not writable", reporter_calls=[{"name": "save_report", "args": {"content": "# r", "topic": "t"}}])
os.remove("./output")

# persist dir read-only
ro = os.path.join(common.DATA, "ro"); os.makedirs(ro); os.chmod(ro, 0o500)
from config import settings
import rag.retriever as R
settings.CHROMA_PERSIST_DIR = os.path.join(ro, "chroma"); R._vector_stores.clear()
run("chroma directory not writable")
os.chmod(ro, 0o700)

with use_config(cfg):
    e = build_embeddings(cfg)
    print("embedding client timeout:", e.client._client.timeout, "max_retries:", e.client._client.max_retries,
          "request_timeout field:", e.request_timeout)
from config.llm import build_chat_model
m = build_chat_model(cfg)
print("chat client timeout:", m.root_client.timeout, "max_retries:", m.root_client.max_retries)
