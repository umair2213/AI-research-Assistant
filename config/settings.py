"""
config/settings.py
─────────────────
Centralised configuration loaded from .env.

LLM provider and key selection lives in config/llm.py.
"""

import math
import os
from dotenv import load_dotenv

load_dotenv()

from config.llm import PROVIDERS  # noqa: E402
from config.logging_setup import get_logger, setup_logging  # noqa: E402
from config.runtime import invoke_with_retry  # noqa: E402

setup_logging()
log = get_logger("llm")


def _number(name: str, default, minimum, maximum):
    """A numeric setting from the environment; a bad value is reported and ignored."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = type(default)(raw)
    except ValueError:
        value = math.nan
    if not minimum <= value <= maximum:
        log.warning("setting %s is not a number from %s to %s; using the default %s",
                    name, minimum, maximum, default)
        return default
    return value


class Settings:
    # Search
    TAVILY_API_KEY: str = os.getenv("TAVILY_API_KEY", "")
    MAX_SEARCH_RESULTS: int = _number("MAX_SEARCH_RESULTS", 5, 1, 20)

    # RAG
    MAX_RAG_CHUNKS: int = _number("MAX_RAG_CHUNKS", 8, 1, 50)

    # Timers (seconds) and agent loop limits
    LLM_TIMEOUT: float = _number("LLM_TIMEOUT", 90.0, 1, 3600)
    REPORT_TIMEOUT: float = _number("REPORT_TIMEOUT", 180.0, 1, 3600)
    WEB_TIMEOUT: float = _number("WEB_TIMEOUT", 20.0, 1, 600)
    RUN_TIMEOUT: float = _number("RUN_TIMEOUT", 600.0, 1, 86400)
    MAX_RESEARCH_ROUNDS: int = _number("MAX_RESEARCH_ROUNDS", 8, 1, 50)
    MAX_REPORT_ROUNDS: int = _number("MAX_REPORT_ROUNDS", 5, 1, 50)

    # MCP
    BRAVE_API_KEY: str = os.getenv("BRAVE_API_KEY", "")

    # LangSmith
    LANGCHAIN_TRACING_V2: str = os.getenv("LANGCHAIN_TRACING_V2", "false")

    def invoke_llm_with_retry(self, runnable, messages, timeout: float | None = None):
        """
        Invoke an LLM (or LLM with tools): 1 attempt + 3 retries for transient errors,
        each with a timer. Raises config.errors.RunError (or a subclass).
        """
        return invoke_with_retry(lambda: runnable.invoke(messages), timeout or self.LLM_TIMEOUT)


settings = Settings()

_provider = os.getenv("LLM_PROVIDER", "").strip().lower()
if _provider and _provider not in PROVIDERS:
    log.warning("LLM_PROVIDER is not one of %s; runs without a UI choice will fail", ", ".join(PROVIDERS))
