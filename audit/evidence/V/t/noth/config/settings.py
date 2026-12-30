"""
config/settings.py
─────────────────
Centralised configuration loaded from .env.

LLM provider and key selection lives in config/llm.py.
"""

import os
from dotenv import load_dotenv

load_dotenv()

from config.logging_setup import get_logger, safe_error, setup_logging  # noqa: E402

setup_logging()
log = get_logger("llm")


class Settings:
    # Search
    TAVILY_API_KEY: str = os.getenv("TAVILY_API_KEY", "")
    MAX_SEARCH_RESULTS: int = int(os.getenv("MAX_SEARCH_RESULTS", "5"))

    # RAG
    MAX_RAG_CHUNKS: int = int(os.getenv("MAX_RAG_CHUNKS", "8"))
    CHROMA_PERSIST_DIR: str = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")

    # MCP
    BRAVE_API_KEY: str = os.getenv("BRAVE_API_KEY", "")

    # LangSmith
    LANGCHAIN_TRACING_V2: str = os.getenv("LANGCHAIN_TRACING_V2", "false")

    def invoke_llm_with_retry(self, runnable, messages):
        """Invoke an LLM (or LLM with tools) robustly with exponential backoff retries."""
        from tenacity import retry, stop_after_attempt, wait_exponential
        @retry(
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=1.5, min=2, max=15),
            reraise=True,
            before_sleep=lambda retry_state: log.warning(
                "LLM call failed (%s), attempt %d, retrying in %.1fs",
                safe_error(retry_state.outcome.exception()),
                retry_state.attempt_number,
                retry_state.next_action.sleep,
            ),
        )
        def _run():
            return runnable.invoke(messages)
        return _run()


settings = Settings()
