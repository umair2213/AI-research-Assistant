"""
tools/builtin_tools.py
───────────────────────
Wraps LangChain's built-in / community tools:
  - TavilySearchResults  (web search)
  - WikipediaQueryRun    (encyclopaedia lookups)

These complement our custom tools and the MCP server.
"""

from __future__ import annotations

from langchain_community.tools import WikipediaQueryRun
from langchain_community.utilities import WikipediaAPIWrapper
try:
    from langchain_tavily import TavilySearch as TavilySearchResults
    _TAVILY_NEW_API = True
except ImportError:
    from langchain_community.tools.tavily_search import TavilySearchResults
    _TAVILY_NEW_API = False

from config import settings


def get_builtin_tools() -> list:
    """
    Returns a list of ready-to-use LangChain built-in tools.

    Tavily  → real-time web search (requires TAVILY_API_KEY)
    Wikipedia → factual / encyclopaedic queries (no key needed)
    """
    tools = []

    # ── Tavily Search ──────────────────────────────────────────────────────────
    if settings.TAVILY_API_KEY:
        import os
        os.environ.setdefault("TAVILY_API_KEY", settings.TAVILY_API_KEY)
        if _TAVILY_NEW_API:
            # langchain_tavily.TavilySearch reads TAVILY_API_KEY from env
            tavily = TavilySearchResults(
                max_results=settings.MAX_SEARCH_RESULTS,
                description=(
                    "A real-time web search engine. "
                    "Use it for current events, recent papers, and up-to-date facts."
                ),
            )
        else:
            tavily = TavilySearchResults(
                max_results=settings.MAX_SEARCH_RESULTS,
                tavily_api_key=settings.TAVILY_API_KEY,
                description=(
                    "A real-time web search engine. "
                    "Use it for current events, recent papers, and up-to-date facts."
                ),
            )
        tools.append(tavily)

    # ── Wikipedia ─────────────────────────────────────────────────────────────
    wiki_wrapper = WikipediaAPIWrapper(top_k_results=2, doc_content_chars_max=4000)
    wiki = WikipediaQueryRun(
        api_wrapper=wiki_wrapper,
        description=(
            "Search Wikipedia for background knowledge, definitions, "
            "and encyclopaedic overviews."
        ),
    )
    tools.append(wiki)

    return tools
