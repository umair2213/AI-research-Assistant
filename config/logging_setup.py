"""
config/logging_setup.py
───────────────────────
Central logging for the whole app.

What gets logged, and what never does:
  • Logged:   node/tool names, counts, sizes (chars), durations, HTTP status codes,
              provider and model names, a short per-run id, exception CLASS names.
  • Never:    API keys, user queries/topics, instructions, scraped page text,
              LLM output, report text, full URLs, file-system paths, tracebacks.

Enforced in code (not by discipline alone):
  1. Every log record passes through a redaction filter before it is written.
     It removes values of secret-looking environment variables, known key
     patterns (sk-, tvly-, AIza, lsv2_, Bearer, key=... in URLs), and absolute paths.
  2. Tracebacks are never written (they contain file paths and source lines).
  3. Exception messages are only shown at LOG_LEVEL=DEBUG, redacted and truncated,
     because a message can echo user input (for example a validation error).
  4. Third-party loggers (httpx, openai, ...) are kept at WARNING, because at INFO
     they print full request URLs including query parameters.

Environment:
  LOG_LEVEL     DEBUG | INFO | WARNING | ERROR      (default INFO)
  LOG_TO_FILE   true | false                        (default true) → logs/app.log
                rotating: 5 MB x 3 files, git-ignored.

Usage:
  from config.logging_setup import get_logger, run_scope, safe_error, url_ref
  log = get_logger("graph")
  log.info("node=%s done in %.2fs", "researcher", 1.2)
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import sys
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterator

FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(module)s:%(lineno)d | run=%(run_id)s | %(message)s"
_APP_LOGGER = "app"
_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_MAX_MESSAGE_CHARS = 300
_THIRD_PARTY_QUIET = (
    "httpx", "httpcore", "urllib3", "openai", "chromadb", "langchain",
    "langsmith", "tenacity", "asyncio", "requests",
)

RUN_ID: ContextVar[str] = ContextVar("run_id", default="-")

# Patterns for secrets that are not in the environment (for example a key typed in the UI).
_SECRET_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"sk-(?:or-v1-)?[A-Za-z0-9_\-]{8,}"), "<api-key>"),
    (re.compile(r"tvly-[A-Za-z0-9_\-]{8,}"), "<api-key>"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "<api-key>"),
    (re.compile(r"lsv2_[A-Za-z0-9_]{8,}"), "<api-key>"),
    (re.compile(r"(?i)bearer\s+[^\s'\"]+"), "Bearer <redacted>"),
    # key=value and key: value, including quoted names ("api_key": "...").
    (re.compile(r"(?i)((?:api[_-]?key|apikey|token|secret|password|authorization|[_-]key)[\"']?\s*[=:]\s*[\"']?)"
                r"(?!Bearer\b)[^\s&'\",}<]+"),
     r"\1<redacted>"),
    (re.compile(r"(?i)([?&](?:key|token|api_key|apikey|access_token)=)[^&\s'\"]+"), r"\1<redacted>"),
    (re.compile(r"(?i)(\bhttps?://)[^/\s'\"@]+@"), r"\1<redacted>@"),
]
# Absolute paths (POSIX and Windows) are replaced so logs never reveal the machine layout.
_PATH_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?<![\w.])/(?:home|Users|root|tmp|var|etc|opt|srv|mnt|media|private|usr|app|workspaces?)/[^\s'\"]*"), "<path>"),
    (re.compile(r"\b[A-Za-z]:\\[^\s'\"]*"), "<path>"),
]

_secret_literals: list[str] = []
_configured = False


# ── Secrets ────────────────────────────────────────────────────────────────────

def _collect_env_secrets() -> list[str]:
    values = set()
    for name, value in os.environ.items():
        if re.search(r"KEY|TOKEN|SECRET|PASSWORD", name, re.IGNORECASE):
            value = value.strip()
            if len(value) >= 8:
                values.add(value)
    return sorted(values, key=len, reverse=True)


def register_secret(value: str) -> None:
    """Add a secret value (for example a UI-entered key) to the redaction list."""
    value = (value or "").strip()
    if len(value) >= 8 and value not in _secret_literals:
        _secret_literals.insert(0, value)


# ── Redaction ──────────────────────────────────────────────────────────────────

def redact(text: str) -> str:
    """Remove secrets and paths from text, then truncate it."""
    for literal in _secret_literals:
        text = text.replace(literal, "<redacted>")
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    for pattern, repl in _PATH_PATTERNS:
        text = pattern.sub(repl, text)
    if len(text) > _MAX_MESSAGE_CHARS:
        text = text[:_MAX_MESSAGE_CHARS] + "…"
    return text


class _RedactingFilter(logging.Filter):
    """Formats the message, redacts it, drops traceback data and attaches the run id."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # a malformed format string must not leak its arguments
            message = "<unformattable log message>"
        # One record is one line: model-controlled text must not forge log lines.
        record.msg = redact(message).replace("\r", "\\r").replace("\n", "\\n")
        record.args = ()
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        record.run_id = RUN_ID.get()
        return True


# ── Public helpers ─────────────────────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    """Logger for a module, for example get_logger('graph') → 'app.graph'."""
    return logging.getLogger(f"{_APP_LOGGER}.{name}")


_URL_IN_TEXT = re.compile(r"(?i)\b(https?://[^/\s'\"?#]+)[^\s'\"]*")


def safe_error(exc: BaseException) -> str:
    """Exception class name only. At DEBUG, also the redacted, truncated message."""
    if logging.getLogger(_APP_LOGGER).isEnabledFor(logging.DEBUG):
        detail = _URL_IN_TEXT.sub(r"\1/…", str(exc))  # never a full URL
        return f"{type(exc).__name__}: {redact(detail)}"
    return type(exc).__name__


def url_ref(url: str) -> str:
    """Short reference for a URL so log lines can be matched without showing the URL."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]


@contextmanager
def run_scope() -> Iterator[str]:
    """Gives every research or edit run a short id that appears on all its log lines."""
    run_id = uuid.uuid4().hex[:8]
    token = RUN_ID.set(run_id)
    try:
        yield run_id
    finally:
        RUN_ID.reset(token)


def setup_logging() -> None:
    """Configure handlers once per process. Safe to call more than once."""
    global _configured
    if _configured:
        return
    _configured = True

    level_name = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    if not isinstance(level, int):
        level = logging.INFO

    _secret_literals.clear()
    for value in _collect_env_secrets():
        register_secret(value)

    formatter = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    flt = _RedactingFilter()

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    console.addFilter(flt)
    handlers: list[logging.Handler] = [console]

    if os.getenv("LOG_TO_FILE", "true").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            _LOG_DIR.mkdir(exist_ok=True)
            file_handler = RotatingFileHandler(
                _LOG_DIR / "app.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(flt)
            handlers.append(file_handler)
        except OSError:
            # Console logging still works; file logging is optional.
            pass

    app_logger = logging.getLogger(_APP_LOGGER)
    app_logger.handlers[:] = handlers
    app_logger.setLevel(level)
    app_logger.propagate = False

    # Root gets the same redacted handlers so third-party warnings are redacted too.
    # Without this, Python's last-resort handler would print them unfiltered.
    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(logging.WARNING)
    for name in _THIRD_PARTY_QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
