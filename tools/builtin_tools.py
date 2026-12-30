"""
tools/builtin_tools.py
───────────────────────
The two general search tools:
  - tavily_search_results  (web search)
  - wikipedia              (encyclopaedia lookups)

Both call their public APIs directly: the LangChain community wrappers send their
requests without any timeout, and the Wikipedia one uses plain HTTP.
"""

from __future__ import annotations

import json
import time

from langchain_core.tools import StructuredTool

from config import settings
from config.logging_setup import get_logger, safe_error
from tools.safe_http import FetchError, fetch, web_timeout

log = get_logger("tools")

_TAVILY_URL = "https://api.tavily.com/search"
_WIKIPEDIA_URL = "https://en.wikipedia.org/w/api.php"
_MAX_QUERY_CHARS = 300
_MAX_RESULT_CHARS = 1500
_MAX_WIKIPEDIA_CHARS = 4000


def _failed(label: str, exc: Exception, started: float) -> str:
    reason = str(exc) if isinstance(exc, FetchError) else "unexpected response"
    log.warning("%s failed error=%s in %.2fs", label, safe_error(exc),
                time.perf_counter() - started)
    return f"[{label} ERROR] Search failed: {reason}"


def tavily_search(query: str) -> str:
    """Real-time web search through the Tavily API."""
    started = time.perf_counter()
    try:
        data = fetch(
            _TAVILY_URL,
            method="POST",
            timeout=web_timeout(),
            headers={"Authorization": f"Bearer {settings.TAVILY_API_KEY}"},
            json_body={"query": query[:_MAX_QUERY_CHARS],
                       "max_results": settings.MAX_SEARCH_RESULTS},
            public_only=False,
        ).json()
        results = [
            {
                "title": str(r.get("title") or "")[:200],
                "url": str(r.get("url") or ""),
                "content": str(r.get("content") or "")[:_MAX_RESULT_CHARS],
            }
            for r in data.get("results") or []
        ]
        log.info("tavily query_chars=%d results=%d in %.2fs",
                 len(query), len(results), time.perf_counter() - started)
        if not results:
            return "No results found."
        return json.dumps({"query": query, "results": results}, ensure_ascii=False)
    except Exception as exc:
        return _failed("Tavily", exc, started)


def wikipedia_search(query: str) -> str:
    """Introductions of the two best matching English Wikipedia articles."""
    started = time.perf_counter()
    try:
        data = fetch(
            _WIKIPEDIA_URL,
            timeout=web_timeout(),
            params={
                "action": "query", "format": "json", "formatversion": "2",
                "generator": "search", "gsrsearch": query[:_MAX_QUERY_CHARS], "gsrlimit": "2",
                "prop": "extracts|info", "exintro": "1", "explaintext": "1", "exlimit": "2",
                "inprop": "url",
            },
            headers={"User-Agent": "AI-Research-Assistant/1.0"},
            public_only=False,
        ).json()
        if "error" in data:
            raise FetchError("Wikipedia rejected the query")
        pages = sorted((data.get("query") or {}).get("pages") or [],
                       key=lambda p: p.get("index", 0))
        text = "\n\n".join(
            f"Page: {p['title']}\nURL: {p.get('fullurl', '')}\nSummary: {p['extract']}"
            for p in pages if p.get("extract")
        )
        log.info("wikipedia query_chars=%d output_chars=%d in %.2fs",
                 len(query), len(text), time.perf_counter() - started)
        return text[:_MAX_WIKIPEDIA_CHARS] or "No good Wikipedia Search Result was found"
    except Exception as exc:
        return _failed("Wikipedia", exc, started)


def get_builtin_tools() -> list:
    """
    Returns a list of ready-to-use LangChain search tools.

    Tavily  → real-time web search (requires TAVILY_API_KEY)
    Wikipedia → factual / encyclopaedic queries (no key needed)
    """
    tools = []

    # ── Tavily Search ──────────────────────────────────────────────────────────
    if settings.TAVILY_API_KEY:
        tools.append(StructuredTool.from_function(
            tavily_search,
            name="tavily_search_results",
            description=(
                "A real-time web search engine. "
                "Use it for current events, recent papers, and up-to-date facts."
            ),
        ))

    # ── Wikipedia ─────────────────────────────────────────────────────────────
    tools.append(StructuredTool.from_function(
        wikipedia_search,
        name="wikipedia",
        description=(
            "Search Wikipedia for background knowledge, definitions, "
            "and encyclopaedic overviews."
        ),
    ))

    return tools
