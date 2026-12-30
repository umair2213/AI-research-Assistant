from common import *
from streamlit.testing.v1 import AppTest
import json, pathlib
os.environ["APP_DIR"] = APP
p = pathlib.Path(APP, "sessions"); p.mkdir(exist_ok=True)
(p / "history.json").write_text(json.dumps([{"topic": "solar", "report": [{"type": "text", "text": "# R"}], "log": [], "ts": "x", "chat": [], "versions": []}]))
at = AppTest.from_file(HARNESS + "/run_app.py", default_timeout=60); at.run()
btns = [b for b in at.button if "solar" in (b.label or "")]
print("fresh session ok:", not at.exception, "| saved chat buttons:", len(btns))
if btns:
    btns[0].click().run(); print("after opening saved chat, exceptions:", [e.value[:80] for e in at.exception], "| New-chat buttons present:", [b.label for b in at.button if "New" in b.label])
