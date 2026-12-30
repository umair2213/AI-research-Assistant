"""Offline test setup: fake credentials, fake LLM on loopback, tracing off, .env never loaded.

    python -m pytest tests

Nothing is written outside pytest's temporary directories, and any connection to a
non-loopback address fails the test that tries it.
"""
import dataclasses
import os
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True

import dotenv  # noqa: E402

dotenv.load_dotenv = lambda *a, **k: False  # keep the developer's real .env out of the tests

for name in list(os.environ):
    if (name.startswith(("LANGCHAIN_", "LANGSMITH_", "LLM_", "MAX_"))
            or name.endswith(("_API_KEY", "_BASE_URL", "_MODEL", "_TIMEOUT", "_PROXY", "_proxy"))
            or name == "APP_PASSWORD"):
        del os.environ[name]
os.environ.update(
    OPENROUTER_API_KEY="fake-test-key-000000000000", LLM_PROVIDER="openrouter",
    LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", LOG_TO_FILE="false",
    ANONYMIZED_TELEMETRY="false", PYTHONDONTWRITEBYTECODE="1",
)

ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(TESTS)]

import pytest  # noqa: E402

import fake_llm  # noqa: E402

_real_connect = socket.socket.connect


def _loopback_only(sock, address):
    if isinstance(address, tuple) and not str(address[0]).startswith(("127.", "::1")):
        raise OSError(f"tests are offline; refused connection to {address[0]}")
    return _real_connect(sock, address)


socket.socket.connect = _loopback_only


def serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="session")
def fake_url():
    server = serve(fake_llm.Handler)
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """Every test gets its own working, output and history directories."""
    import storage.history
    import tools.custom_tools

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(tools.custom_tools, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(storage.history, "_default",
                        storage.history.History(tmp_path / "sessions", tmp_path / "output"))
    return tmp_path


@pytest.fixture
def llm(fake_url, monkeypatch):
    """Point the providers at the fake LLM. Returns its script list (fill it with llm[:] = ...)."""
    from config import llm as cfg
    from config import runtime

    for name, spec in list(cfg.PROVIDERS.items()):
        if spec.base_url:
            monkeypatch.setitem(cfg.PROVIDERS, name, dataclasses.replace(spec, base_url=fake_url))
    monkeypatch.setattr(runtime, "_BACKOFF", (0.0, 0.0, 0.0))
    fake_llm.SCRIPT.clear()
    fake_llm.LOG.clear()
    yield fake_llm.SCRIPT
    fake_llm.SCRIPT.clear()


def chat_requests():
    return [e for e in fake_llm.LOG if e["path"].endswith("/chat/completions")]


@pytest.fixture
def web(monkeypatch):
    """A loopback web server the scraper is allowed to reach. Set web.pages[path] = (status, headers, body)."""
    import tools.safe_http

    pages, hits = {}, []

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            hits.append(self.path)
            status, headers, body = pages.get(self.path, (404, {}, b""))
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

    server = serve(Page)
    real = tools.safe_http.is_public_address
    monkeypatch.setattr(tools.safe_http, "is_public_address", lambda a: a == "127.0.0.1" or real(a))

    class Web:
        base = f"http://127.0.0.1:{server.server_port}"

    Web.pages, Web.hits = pages, hits
    yield Web
    server.shutdown()
