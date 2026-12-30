import os, sys
os.environ["APP_DIR"] = "/tmp/claude-1000/s/196745769850/scratchpad/agents/D/app"
os.environ["FAKE_LLM_URL"] = "http://127.0.0.1:8761/v1"
from streamlit.testing.v1 import AppTest
os.environ["LLM_PROVIDER"] = "opnai"
at = AppTest.from_file("/tmp/claude-1000/s/196745769850/scratchpad/harness/run_app.py", default_timeout=60).run()
print("bad LLM_PROVIDER -> sidebar errors:", [e.value for e in at.sidebar.error], "| provider selected:", at.selectbox[0].value, "| exceptions:", [e.message for e in at.exception])
