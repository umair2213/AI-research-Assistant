"""
config/settings.py
─────────────────
Centralised configuration loaded from .env
"""

import os
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_API_BASE = os.getenv("OPENROUTER_API_BASE", "https://api.openrouter.ai/v1")

if OPENROUTER_API_KEY and not os.getenv("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = OPENROUTER_API_KEY
if OPENROUTER_API_BASE and not os.getenv("OPENAI_API_BASE"):
    os.environ["OPENAI_API_BASE"] = OPENROUTER_API_BASE


class Settings:
    # LLM
    OPENROUTER_API_KEY: str = OPENROUTER_API_KEY
    OPENROUTER_API_BASE: str = OPENROUTER_API_BASE
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_API_BASE: str = os.getenv("OPENAI_API_BASE", OPENROUTER_API_BASE)
    LLM_MODEL: str = os.getenv("LLM_MODEL", "google/gemma-4-26b-a4b-it:free")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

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
                f"\n⚠️ LLM call failed: {retry_state.outcome.exception()}. "
                f"Retrying in {retry_state.next_action.sleep:.1f}s..."
            )
        )
        def _run():
            return runnable.invoke(messages)
        return _run()


settings = Settings()
