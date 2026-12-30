import logging
import threading
import time

import pytest

from config import llm as cfg
from config import runtime
from config.errors import AuthError, QuotaError, RunCancelled, RunError, RunTimeout
from config.logging_setup import redact, register_secret, safe_error
from config.settings import _number


def test_ui_key_wins_over_env():
    assert cfg.make_config("openrouter", "", "typed-key-123456").api_key == "typed-key-123456"
    assert cfg.make_config("openrouter", "").api_key.startswith("fake-test-key")


def test_key_is_not_in_repr():
    assert "typed-key" not in repr(cfg.make_config("openrouter", "", "typed-key-123456"))


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(cfg.ConfigError):
        cfg.env_config()
    with pytest.raises(ValueError):
        cfg.make_config("nope", "")


def test_first_provider_with_a_key_wins(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER")
    monkeypatch.delenv("OPENROUTER_API_KEY")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key-123456789")
    assert cfg.env_config().provider == "gemini"
    monkeypatch.setenv("GEMINI_API_KEY", "your_key_here")
    assert not cfg.env_config().is_ready


def test_missing_key_message(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(cfg.MissingKeyError, match="OPENROUTER_API_KEY"):
        cfg.build_chat_model()


def test_anthropic_request_has_no_temperature():
    config = cfg.make_config("anthropic", "", "fake-key-123456")
    payload = cfg.build_chat_model(config, temperature=0.3)._get_request_payload("hi")
    assert "temperature" not in payload


def test_as_text_keeps_only_text_blocks():
    blocks = [{"type": "thinking", "thinking": "no"}, {"type": "text", "text": "yes"}, "!"]
    assert cfg.as_text(blocks) == "yes!"
    assert cfg.as_text(None) == ""


@pytest.mark.parametrize("raw", ["abc", "-1", "0", "nan", "inf", "999999999"])
def test_bad_number_falls_back_to_default(monkeypatch, raw):
    monkeypatch.setenv("T_SETTING", raw)
    assert _number("T_SETTING", 90.0, 1, 3600) == 90.0


@pytest.mark.parametrize("text", [
    "key sk-abcdefgh12345678 rejected",
    '{"api_key": "abcdefgh12345678"}',
    "Authorization: Bearer abcdefgh12345678",
    "https://x.test/?key=abcdefgh12345678",
])
def test_redact_masks_keys(text):
    assert "abcdefgh12345678" not in redact(text)


def test_registered_secret_and_paths_are_redacted():
    register_secret("my-very-own-secret")
    out = redact("bad my-very-own-secret in /home/someone/project/x.py")
    assert "my-very-own-secret" not in out and "/home/" not in out


def test_safe_error_hides_the_message_above_debug():
    logging.getLogger("app").setLevel(logging.INFO)
    assert safe_error(ValueError("private topic")) == "ValueError"


class HttpError(Exception):
    def __init__(self, status):
        super().__init__("boom")
        self.status_code = status


@pytest.mark.parametrize("status,attempts,error", [
    (429, 4, QuotaError), (402, 4, QuotaError), (401, 1, AuthError), (403, 1, AuthError),
    (500, 4, RunError), (400, 1, RunError), (404, 1, RunError),
])
def test_retry_policy(monkeypatch, status, attempts, error):
    monkeypatch.setattr(runtime, "_BACKOFF", (0.0, 0.0, 0.0))
    calls = []

    def fail():
        calls.append(1)
        raise HttpError(status)

    with pytest.raises(error):
        runtime.invoke_with_retry(fail, 5)
    assert len(calls) == attempts


def test_hanging_call_times_out_and_cancel_is_prompt():
    release = threading.Event()
    with pytest.raises(RunTimeout):
        runtime.call_with_timeout(release.wait, 0.2)
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    started = time.monotonic()
    with runtime.use_run(runtime.Run(30, None, cancel)), pytest.raises(RunCancelled):
        runtime.call_with_timeout(release.wait, 20)
    assert time.monotonic() - started < 2
    release.set()
