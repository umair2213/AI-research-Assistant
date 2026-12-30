"""Streamlit entry point that runs the app against the fake LLM.

    APP_DIR=<your copy> FAKE_LLM_URL=http://127.0.0.1:<port>/v1 \
    <venv>/bin/streamlit run <harness>/run_app.py --server.headless true \
        --server.address 127.0.0.1 --server.port <port> --browser.gatherUsageStats false
Run it with cwd = APP_DIR so .streamlit/config.toml is picked up.
"""
import os
import sys

sys.path[:0] = [os.environ["APP_DIR"], os.path.dirname(os.path.abspath(__file__))]
import patch_llm  # noqa: E402,F401
import main  # noqa: E402

main.streamlit_app()
