"""
mcp_server/mcp_client.py
─────────────────────────
LangChain tools for the research agent. No MCP protocol connection is made here:

  1. The arXiv and citation tools call the functions of our MCP server module
     (research_mcp_server.py) directly, in this process.
  2. The Brave search tool calls the Brave Search REST API over HTTPS.

The "mcp" in the tool names is historical. To use the server over MCP (stdio),
run research_mcp_server.py from an MCP client; see stdio_client_spike.py.
"""

from __future__ import annotations

import json
import time
from typing import Any

from langchain.tools import tool

from config import settings
from config.logging_setup import get_logger, safe_error
from tools.safe_http import FetchError, fetch, web_timeout

log = get_logger("mcp")


# ── Helper: run our local MCP server and call a tool ─────────────────────────

def _call_local_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> str:
    """
    Calls one of the MCP server's tool functions in this process.

    The server is not started and nothing is sent over MCP: the module is imported
    and its function called like any other.
    """
    try:
        # Imported on first use: it pulls in FastMCP.
        from fastmcp.exceptions import ToolError

        from mcp_server import research_mcp_server as server
    except Exception as exc:
        log.warning("local mcp tool=%s failed: %s", tool_name, safe_error(exc))
        return "[MCP ERROR] The local MCP server could not be loaded."

    functions = {
        "fetch_arxiv_papers": server.fetch_arxiv_papers,
        "format_citation": server.format_citation,
    }
    if tool_name not in functions:
        log.warning("local mcp unknown tool=%s", tool_name)
        return f"[MCP ERROR] Unknown tool: {tool_name}"
    try:
        return functions[tool_name](**arguments)
    except ToolError as exc:  # raised by the server with a message that is safe to show
        log.warning("local mcp tool=%s failed: %s", tool_name, safe_error(exc))
        return f"[MCP ERROR] {exc}"
    except Exception as exc:
        log.warning("local mcp tool=%s failed: %s", tool_name, safe_error(exc))
        return f"[MCP ERROR] {tool_name} failed ({type(exc).__name__})."


# ── arXiv and citation tools ───────────────────────────────────────────────────

def get_local_mcp_tools() -> list[tool]:
    """
    Returns LangChain Tool wrappers around the functions that the MCP server
    also exposes.
    """

    def arxiv_search(query: str) -> str:
        """Search arXiv with the MCP server's function."""
        started = time.perf_counter()
        result = _call_local_mcp_tool(
            "fetch_arxiv_papers",
            {"query": query, "max_results": 5},
        )
        log.info("arxiv query_chars=%d output_chars=%d in %.2fs",
                 len(query), len(result), time.perf_counter() - started)
        return result

    def format_citation(paper_json: str) -> str:
        """Format a citation. Input: JSON with title/authors/year/url."""
        usage = "Provide a JSON object: {title, authors, year, url}"
        try:
            data = json.loads(paper_json)
        except json.JSONDecodeError:
            return f"[Citation ERROR] Invalid JSON input. {usage}"
        if not isinstance(data, dict) or "title" not in data or "authors" not in data:
            return f"[Citation ERROR] title and authors are required. {usage}"
        # An arXiv record carries extra fields (abstract, ...); pass only the known ones.
        known = ("title", "authors", "year", "url", "journal", "published")
        return _call_local_mcp_tool("format_citation", {k: data[k] for k in known if k in data})

    return [
        tool(
            "arxiv_search_mcp",
            arxiv_search,
            description=(
                "Search ArXiv for academic papers, most relevant first. "
                "Input: a search query string. Returns titles, abstracts, and URLs."
            ),
        ),
        tool(
            "format_citation_mcp",
            format_citation,
            description=(
                "Format a paper into APA citation style. "
                "Input: JSON string with keys: title (str), authors (list), year (str), url (str)."
            ),
        ),
    ]



# ── Brave web search (REST API) ───────────────────────────────────────────────

def get_remote_mcp_tools() -> list[tool]:
    """
    Returns the Brave web search tool, which calls the Brave Search REST API.

    Returns an empty list without BRAVE_API_KEY, so the model is never offered a
    search tool that cannot work.
    """
    if not settings.BRAVE_API_KEY:
        log.info("brave search disabled: BRAVE_API_KEY not set")
        return []

    def brave_web_search(query: str) -> str:
        """Search the web with the Brave Search API."""
        started = time.perf_counter()
        try:
            response = fetch(
                "https://api.search.brave.com/res/v1/web/search",
                timeout=web_timeout(),
                headers={
                    "Accept": "application/json",
                    "X-Subscription-Token": settings.BRAVE_API_KEY,
                },
                params={"q": query[:400], "count": 5},
                public_only=False,
            )
            data = response.json()

            results = (data.get("web") or {}).get("results") or []
            log.info("brave query_chars=%d status=%s results=%d in %.2fs",
                     len(query), response.status, len(results),
                     time.perf_counter() - started)
            formatted = []
            for r in results[:5]:
                formatted.append(
                    f"**{str(r.get('title') or '')[:200]}**\n"
                    f"URL: {r.get('url') or ''}\n"
                    f"Snippet: {str(r.get('description') or 'N/A')[:500]}\n"
                )
            return "\n---\n".join(formatted) if formatted else "No results found."

        except Exception as exc:
            reason = str(exc) if isinstance(exc, FetchError) else "unexpected response"
            log.warning("brave query_chars=%d failed error=%s", len(query), safe_error(exc))
            return f"[Brave MCP ERROR] Search failed: {reason}"

    return [
        tool(
            "brave_search_remote_mcp",
            brave_web_search,
            description=(
                "Search the web using Brave Search. "
                "Returns diverse web results complementing Tavily. "
                "Use for broad research queries."
            ),
        )
    ]


def get_all_mcp_tools() -> list[tool]:
    """Returns the arXiv, citation and Brave search tools."""
    return get_local_mcp_tools() + get_remote_mcp_tools()
