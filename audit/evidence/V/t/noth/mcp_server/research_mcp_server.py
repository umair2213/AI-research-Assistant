"""
mcp_server/research_mcp_server.py
───────────────────────────────────
A custom MCP (Model Context Protocol) server built with FastMCP.

Exposes two tools to any MCP-compatible client (Claude Desktop, LangChain, etc.):
  1. fetch_arxiv_papers  – searches ArXiv for recent research papers
  2. format_citation     – formats a paper into APA citation style

Run this server independently:
    python mcp_server/research_mcp_server.py

Then connect to it via stdio transport in your agent (see mcp_client.py).
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

# FastMCP makes building MCP servers extremely simple
from fastmcp import FastMCP

# ── Initialise the MCP server ─────────────────────────────────────────────────
mcp = FastMCP(
    name="ResearchAssistantMCP",
)


# ── Tool 1: ArXiv Paper Search ────────────────────────────────────────────────

@mcp.tool()
def fetch_arxiv_papers(query: str, max_results: int = 5) -> str:
    """
    Search ArXiv for recent academic papers on a given topic.

    Args:
        query: Search query (e.g. 'LangGraph multi-agent systems')
        max_results: Number of papers to return (default 5, max 20)

    Returns:
        JSON string with list of papers including title, authors, abstract, url
    """
    max_results = min(max_results, 20)
    encoded_query = urllib.parse.quote(query)
    url = (
        f"http://export.arxiv.org/api/query"
        f"?search_query=all:{encoded_query}"
        f"&start=0&max_results={max_results}"
        f"&sortBy=submittedDate&sortOrder=descending"
    )

    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            xml_data = response.read().decode("utf-8")
    except Exception as exc:
        return json.dumps({"error": str(exc)})

    # Parse XML response
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_data)
    papers = []

    for entry in root.findall("atom:entry", ns):
        title_el = entry.find("atom:title", ns)
        summary_el = entry.find("atom:summary", ns)
        published_el = entry.find("atom:published", ns)
        link_el = entry.find("atom:id", ns)

        authors = [
            a.find("atom:name", ns).text
            for a in entry.findall("atom:author", ns)
            if a.find("atom:name", ns) is not None
        ]

        papers.append(
            {
                "title": title_el.text.strip() if title_el is not None else "N/A",
                "authors": authors,
                "abstract": summary_el.text.strip()[:500] if summary_el is not None else "N/A",
                "published": published_el.text[:10] if published_el is not None else "N/A",
                "url": link_el.text.strip() if link_el is not None else "N/A",
            }
        )

    return json.dumps({"papers": papers, "total_found": len(papers)}, indent=2)


# ── Tool 2: APA Citation Formatter ───────────────────────────────────────────

@mcp.tool()
def format_citation(
    title: str,
    authors: list[str],
    year: str,
    url: str,
    journal: str = "arXiv preprint",
) -> str:
    """
    Format a research paper into APA 7th edition citation style.

    Args:
        title:   Paper title
        authors: List of author names (First Last format)
        year:    Publication year
        url:     Link to the paper
        journal: Journal or preprint server name

    Returns:
        Formatted APA citation string
    """
    if not authors:
        author_str = "Unknown Author"
    elif len(authors) == 1:
        parts = authors[0].split()
        author_str = f"{parts[-1]}, {'. '.join(p[0] for p in parts[:-1])}."
    else:
        formatted = []
        for author in authors[:6]:  # APA caps at 6 then et al.
            parts = author.split()
            if len(parts) >= 2:
                formatted.append(f"{parts[-1]}, {'. '.join(p[0] for p in parts[:-1])}.")
            else:
                formatted.append(author)
        author_str = ", ".join(formatted)
        if len(authors) > 6:
            author_str += ", ... et al."

    accessed = datetime.now().strftime("%B %d, %Y")
    citation = f"{author_str} ({year}). {title}. *{journal}*. Retrieved {accessed}, from {url}"
    return citation


# ── Resource: Server Info ──────────────────────────────────────────────────────

@mcp.resource("info://server")
def server_info() -> str:
    """Returns metadata about this MCP server."""
    return json.dumps(
        {
            "name": "ResearchAssistantMCP",
            "tools": ["fetch_arxiv_papers", "format_citation"],
            "description": "Academic research tools for AI Research Assistant",
            "author": "AI Research Assistant Project",
        },
        indent=2,
    )


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # stdout is the MCP protocol channel under stdio transport; anything printed
    # there corrupts the JSON-RPC stream. Diagnostics must go to stderr.
    print("Starting ResearchAssistantMCP server via stdio transport...", file=sys.stderr)
    mcp.run(transport="stdio")
