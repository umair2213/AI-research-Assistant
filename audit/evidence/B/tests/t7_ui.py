"""What the UI user sees on failed / degenerate runs (streamlit AppTest, headless)."""
import shutil, tempfile, time
from common import *
from streamlit.testing.v1 import AppTest
from config import settings
import rag.retriever as R

os.environ["APP_DIR"] = APP

def run(sc, label, topic="solar panels"):
    shutil.rmtree(APP + "/sessions", ignore_errors=True)
    settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_"); R._vector_stores.clear()
    script(sc)
    at = AppTest.from_file(HARNESS + "/run_app.py", default_timeout=120); at.run()
    t = time.time(); at.chat_input[0].set_value(topic).run()
    st_ = at.session_state
    hist = st_["history"]
    print(f"[{label}]\n   st.error={[e.value[:200] for e in at.error]}\n   exceptions={[e.value[:200] for e in at.exception]}\n"
          f"   session.report type={type(st_['report']).__name__} value={str(st_['report'])[:90]!r} history_entries={len(hist)} running={st_['running']}")
    return at

run({"researcher": [{"tool_calls": [{"name": "format_citation_mcp", "args": {"paper_json": "x"}}], "loop": True}]}, "U1 loop limit")
run({"supervisor": [{"status": 401, "loop": True}]}, "U2 bad API key")
run({"reporter": [{"content": "", "tool_calls": [{"name": "save_report", "args": {"content": "# R\n" + "x" * 500, "topic": "solar"}}]},
                  {"content": "I have saved the report."}]}, "U3 report only in save_report")
run({"reporter": [{"content": ""}]}, "U4 empty final completion")
run({"reporter": [{"content": [{"type": "text", "text": "# Report\nbody"}]}]}, "U5 list-of-blocks content")
run({"reporter": [{"content": "# Real Report\n\n## Exec\nSolar panels conv", "finish_reason": "length"}]}, "U6 truncated report")
