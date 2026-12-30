"""
mcp_server/mcp_client.py
─────────────────────────
Bridges LangChain agents with MCP servers:

  1. LOCAL MCP  – our custom ResearchAssistantMCP (stdio transport)
  2. REMOTE MCP – Brave Search MCP over SSE/HTTP (demonstrates remote MCP usage)

The functions here return LangChain-compatible Tool objects so they can be
dropped straight into any LangGraph agent node.
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

import time

from langchain.tools import tool

from config import settings
from config.logging_setup import get_logger, safe_error

log = get_logger("mcp")


# ── Helper: run our local MCP server and call a tool ─────────────────────────

def _call_local_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> str:
    """
    Calls a local MCP server tool.

    FastMCP v3 runs a persistent async server process (not a one-shot subprocess),
    so we import the tool functions directly from the server module.
    In a production setup, you would connect via:
      - stdio transport: MCP SDK ClientSession over a persistent subprocess
      - SSE/HTTP transport: httpx client connecting to a running FastMCP server

    The MCP server module (research_mcp_server.py) is kept as a fully-compliant
    FastMCP server to demonstrate the MCP protocol and enable Claude Desktop integration.
    """
    try:
        # Import the decorated tool functions from our MCP server module
        import importlib.util
        import os

        # Resolve the server path relative to the project root
        server_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "research_mcp_server.py",
        )
        spec = importlib.util.spec_from_file_location("research_mcp_server", server_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        # Dispatch to the correct function
        if tool_name == "fetch_arxiv_papers":
            return module.fetch_arxiv_papers(**arguments)
        elif tool_name == "format_citation":
            return module.format_citation(**arguments)
        else:
            log.warning("local mcp unknown tool=%s", tool_name)
            return f"[MCP ERROR] Unknown tool: {tool_name}"
    except Exception as exc:
        log.warning("local mcp tool=%s failed: %s", tool_name, safe_error(exc))
        return f"[MCP ERROR] {exc}"


# ── Local MCP: ArXiv search tool ──────────────────────────────────────────────

def get_local_mcp_tools() -> list[tool]:
    """
    Returns LangChain Tool wrappers around our local MCP server's tools.
    This lets a LangGraph agent call our custom MCP server just like any tool.
    """

    def arxiv_search(query: str) -> str:
        """Search ArXiv via our local MCP server."""
        started = time.perf_counter()
        result = _call_local_mcp_tool(
            "fetch_arxiv_papers",
            {"query": query, "max_results": 5},
        )
        log.info("arxiv query_chars=%d output_chars=%d in %.2fs",
                 len(query), len(result), time.perf_counter() - started)
        return result

    def format_citation(paper_json: str) -> str:
        """Format a citation via our local MCP server. Input: JSON with title/authors/year/url."""
        try:
            data = json.loads(paper_json)
            return _call_local_mcp_tool("format_citation", data)
        except json.JSONDecodeError:
            return "[Citation Tool] Invalid JSON input. Provide: {title, authors, year, url}"

    return [
        tool(
            "arxiv_search_mcp",
            arxiv_search,
            description=(
                "Search ArXiv for recent academic papers using our local MCP server. "
                "Input: a search query string. Returns titles, abstracts, and URLs."
            ),
        ),
        tool(
            "format_citation_mcp",
            format_citation,
            description=(
                "Format a paper into APA citation style using our local MCP server. "
                "Input: JSON string with keys: title (str), authors (list), year (str), url (str)."
            ),
        ),
    ]



# ── Remote MCP: Brave Search (SSE transport) ──────────────────────────────────

def get_remote_mcp_tools() -> list[tool]:
    """
    Demonstrates connecting to a REMOTE MCP server.

    In production this uses httpx + SSE to connect to a hosted MCP endpoint.
    For portability, we implement a REST fallback using Brave Search API directly
    (same endpoint the Brave MCP server exposes) so the project works without
    running a separate SSE server.

    This shows you understand:
      - Remote MCP server architecture (SSE/HTTP transport)
      - How to connect to third-party MCP servers
    """
    import httpx

    if not settings.BRAVE_API_KEY:
        log.info("brave search disabled: BRAVE_API_KEY not set")

    def brave_web_search(query: str) -> str:
        """
        Calls Brave Search API — the same endpoint exposed by the official
        Brave Search MCP server (https://github.com/modelcontextprotocol/servers).

        In a full setup, replace this with an SSE MCP client connecting to:
          npx @modelcontextprotocol/server-brave-search
        """
        if not settings.BRAVE_API_KEY:
            return (
                "[Brave MCP] BRAVE_API_KEY not set. "
                "Add it to .env to enable remote MCP search. "
                "Get a free key at https://brave.com/search/api/"
            )

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    headers={
                        "Accept": "application/json",
                        "X-Subscription-Token": settings.BRAVE_API_KEY,
                    },
                    params={"q": query, "count": 5},
                )
                response.raise_for_status()
                data = response.json()

                results = data.get("web", {}).get("results", [])
                log.info("brave query_chars=%d status=%s results=%d in %.2fs",
                         len(query), response.status_code, len(results),
                         time.perf_counter() - started)
                formatted = []
                for r in results:
                    formatted.append(
                        f"**{r.get('title')}**\n"
                        f"URL: {r.get('url')}\n"
                        f"Snippet: {r.get('description', 'N/A')}\n"
                    )
                return "\n---\n".join(formatted) if formatted else "No results found."

        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            log.warning("brave query_chars=%d failed status=%s error=%s",
                        len(query), status or "-", safe_error(exc))
            return f"[Brave MCP ERROR] {exc}"

    return [
        tool(
            "brave_search_remote_mcp",
            brave_web_search,
            description=(
                "Search the web using Brave Search via Remote MCP server. "
                "Returns diverse web results complementing Tavily. "
                "Use for broad research queries."
            ),
        )
    ]


def get_all_mcp_tools() -> list[tool]:
    """Returns all MCP tools (local + remote) combined."""
    return get_local_mcp_tools() + get_remote_mcp_tools()
