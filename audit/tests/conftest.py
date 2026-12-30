"""Offline test setup: fake credentials, fake LLM on loopback, tracing off, .env never loaded.

Run from the project root (use a throwaway copy if you do not want any files created):
    PYTHONDONTWRITEBYTECODE=1 python -m pytest audit/tests -p no:cacheprovider
"""
import dataclasses
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dotenv
import pytest

dotenv.load_dotenv = lambda *a, **k: False  # keep the developer's real .env out of the tests
sys.dont_write_bytecode = True

for name in list(os.environ):
    if name.startswith(("LANGCHAIN_", "LANGSMITH_")) or name.endswith(("_API_KEY", "_BASE_URL", "_MODEL")):
        del os.environ[name]
os.environ.update(
    OPENROUTER_API_KEY="fake-test-key-000000000000", LLM_PROVIDER="openrouter",
    LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", LOG_TO_FILE="false",
    ANONYMIZED_TELEMETRY="false",
)

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

import fake_llm  # noqa: E402


def _serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="session")
def fake_url():
    server = _serve(fake_llm.Handler)
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


@pytest.fixture
def llm(fake_url, tmp_path, monkeypatch):
    """Fresh fake LLM script, store directory and working directory. Returns the script list."""
    from config import llm as cfg, settings
    import rag.retriever as retriever

    for name, spec in list(cfg.PROVIDERS.items()):
        if spec.base_url:
            monkeypatch.setitem(cfg.PROVIDERS, name, dataclasses.replace(spec, base_url=fake_url))
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    retriever._vector_stores.clear()
    monkeypatch.chdir(tmp_path)
    fake_llm.SCRIPT.clear()
    fake_llm.LOG.clear()
    yield fake_llm.SCRIPT
    retriever._vector_stores.clear()


@pytest.fixture
def internal_page():
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<p>INTERNAL-ONLY-CONTENT</p>")

    server = _serve(Page)
    yield f"http://127.0.0.1:{server.server_port}/admin"
    server.shutdown()
