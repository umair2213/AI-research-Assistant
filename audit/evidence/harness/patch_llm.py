"""Point every OpenAI-compatible provider at the fake server. Import BEFORE using the app.

Usage (cwd = your private copy of the app):
    import sys; sys.path[:0] = [APP_DIR, HARNESS_DIR]
    import patch_llm            # reads FAKE_LLM_URL (default http://127.0.0.1:8700/v1)
    from agents.research_graph import run_research
"""
import dataclasses
import os

from config import llm

URL = os.environ.get("FAKE_LLM_URL", "http://127.0.0.1:8700/v1")
for name, spec in list(llm.PROVIDERS.items()):
    if spec.base_url is not None:
        llm.PROVIDERS[name] = dataclasses.replace(spec, base_url=URL)
