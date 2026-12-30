"""
mcp_server/stdio_client_spike.py
────────────────────────────────
Standalone proof of concept: a real MCP client (fastmcp.Client) that launches
our custom server over STDIO, discovers its tools, and invokes one.

Not imported by the application. Run it with the project venv:
    .venv/bin/python mcp_server/stdio_client_spike.py

It also checks how the async MCP client can be called from the synchronous
code paths the LangGraph pipeline uses (graph.invoke, Streamlit worker threads).
"""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

SERVER_PATH = Path(__file__).resolve().parent / "research_mcp_server.py"


def _transport() -> PythonStdioTransport:
    # Launch the server as a subprocess speaking JSON-RPC over stdin/stdout.
    return PythonStdioTransport(str(SERVER_PATH))


async def discover_tools() -> list[str]:
    async with Client(_transport()) as client:
        tools = await client.list_tools()
        return [t.name for t in tools]


async def call_fetch_arxiv(query: str, max_results: int = 2) -> str:
    async with Client(_transport()) as client:
        result = await client.call_tool(
            "fetch_arxiv_papers",
            {"query": query, "max_results": max_results},
        )
        if getattr(result, "is_error", False):
            raise RuntimeError(f"MCP tool reported an error: {result}")
        return result.content[0].text


# ── Synchronous bridge ────────────────────────────────────────────────────────

def call_fetch_arxiv_sync(query: str, max_results: int = 2) -> str:
    """Sync wrapper: a fresh event loop and a fresh stdio session per call."""
    return asyncio.run(call_fetch_arxiv(query, max_results))


def _demo() -> None:
    print(f"Server script: {SERVER_PATH}")

    t0 = time.time()
    names = asyncio.run(discover_tools())
    print(f"\n[1] Discovered {len(names)} tools over STDIO in {time.time() - t0:.2f}s: {names}")

    t0 = time.time()
    text = call_fetch_arxiv_sync("LangGraph multi-agent systems", max_results=2)
    print(f"\n[2] Sync call (plain, like graph.invoke) in {time.time() - t0:.2f}s:")
    print(text[:600], "..." if len(text) > 600 else "")

    box: dict = {}

    def worker() -> None:
        try:
            box["text"] = call_fetch_arxiv_sync("retrieval augmented generation", max_results=1)
        except Exception as exc:  # report, don't hide
            box["error"] = repr(exc)

    t0 = time.time()
    th = threading.Thread(target=worker)
    th.start()
    th.join()
    if "error" in box:
        print(f"\n[3] Worker-thread call FAILED: {box['error']}")
    else:
        print(f"\n[3] Worker-thread call (like Streamlit) OK in {time.time() - t0:.2f}s, "
              f"{len(box['text'])} chars returned")

    print("\nServer stderr is not shown here; stdout carried only JSON-RPC.", file=sys.stderr)


if __name__ == "__main__":
    _demo()
