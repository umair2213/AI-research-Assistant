"""
config/settings.py
─────────────────
Centralised configuration loaded from .env.

LLM provider and key selection lives in config/llm.py.
"""

import os
from dotenv import load_dotenv

load_dotenv()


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
            before_sleep=lambda retry_state: print(
                f"\nLLM call failed: {retry_state.outcome.exception()}. "
                f"Retrying in {retry_state.next_action.sleep:.1f}s..."
            )
        )
        def _run():
            return runnable.invoke(messages)
        return _run()


settings = Settings()
