"""CLI entry against the fake LLM: python cli.py <args...>  (same as python main.py <args>)."""
import os, sys
S = "/tmp/claude-1000/s/196745769850/scratchpad"
sys.path[:0] = [S + "/agents/D/app", S + "/harness"]
os.environ.setdefault("FAKE_LLM_URL", "http://127.0.0.1:8761/v1")
import patch_llm  # noqa
import main  # noqa
main.main()
