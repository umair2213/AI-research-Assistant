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
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

# The server checks PyPI for a newer FastMCP at startup unless told not to.
os.environ.setdefault("FASTMCP_CHECK_FOR_UPDATES", "off")

# FastMCP makes building MCP servers extremely simple
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

# Run as a script, only mcp_server/ is on the path; the project root is needed too.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from tools.safe_http import FetchError, fetch, web_timeout  # noqa: E402

_ARXIV_URL = "https://export.arxiv.org/api/query"
_ATOM = {"atom": "http://www.w3.org/2005/Atom"}
_MAX_QUERY_CHARS = 300
_MAX_TERMS = 8
# arXiv asks clients to leave this long between requests.
_ARXIV_PAUSE = 3.0
_STOP_WORDS = frozenset("""
a about an and andnot are as at be between by can do does for from how in into is it its
latest new of on or over paper papers recent research that the their these this to using
versus via vs was what when where which why will with
""".split())


# ── Initialise the MCP server ─────────────────────────────────────────────────
mcp = FastMCP(
    name="ResearchAssistantMCP",
)


# ── Tool 1: ArXiv Paper Search ────────────────────────────────────────────────

def _search_terms(query: str) -> list[str]:
    """Meaningful words of a query. Punctuation that is arXiv query syntax is dropped."""
    words = re.findall(r"\w+(?:[-.'+]\w+)*", query[:_MAX_QUERY_CHARS])
    terms = [w for w in words if w.lower() not in _STOP_WORDS and len(w) > 1]
    return list(dict.fromkeys(terms or words))[:_MAX_TERMS]


def _search_expressions(terms: list[str]) -> list[str]:
    """All terms first, then progressively fewer, so a long query still finds something."""
    counts = dict.fromkeys([len(terms), max(2, len(terms) // 2), 2])
    return [
        " AND ".join(f'all:"{t}"' if not t.isalnum() else f"all:{t}" for t in terms[:n])
        for n in counts if n <= len(terms)
    ] or [f"all:{terms[0]}"]


def _parse_feed(xml_data: bytes) -> list[dict]:
    root = ET.fromstring(xml_data)
    papers = []
    for entry in root.findall("atom:entry", _ATOM):
        def text(tag: str) -> str:
            return " ".join((entry.findtext(f"atom:{tag}", "", _ATOM) or "").split())

        link = text("id")
        if "/api/errors" in link:
            raise ToolError("arXiv rejected the query")
        authors = [
            name for a in entry.findall("atom:author", _ATOM)
            if (name := (a.findtext("atom:name", "", _ATOM) or "").strip())
        ]
        papers.append(
            {
                "title": text("title") or "N/A",
                "authors": authors,
                "abstract": text("summary")[:500] or "N/A",
                "published": text("published")[:10] or "N/A",
                "url": re.sub(r"^http://", "https://", link) or "N/A",
            }
        )
    return papers


@mcp.tool()
def fetch_arxiv_papers(query: str, max_results: int = 5) -> str:
    """
    Search ArXiv for academic papers on a given topic, most relevant first.

    Args:
        query: Search query (e.g. 'LangGraph multi-agent systems')
        max_results: Number of papers to return (default 5, max 20)

    Returns:
        JSON string with list of papers including title, authors, abstract, url
    """
    max_results = max(1, min(int(max_results), 20))
    terms = _search_terms(query)
    if not terms:
        raise ToolError("the search query is empty")

    deadline = time.monotonic() + web_timeout()
    papers: list[dict] = []
    for attempt, expression in enumerate(_search_expressions(terms)):
        if attempt:
            if deadline - time.monotonic() <= _ARXIV_PAUSE:
                break
            time.sleep(_ARXIV_PAUSE)
        try:
            response = fetch(
                _ARXIV_URL,
                timeout=deadline - time.monotonic(),
                params={"search_query": expression, "start": 0, "max_results": max_results,
                        "sortBy": "relevance", "sortOrder": "descending"},
                headers={"User-Agent": "AI-Research-Assistant/1.0"},
                public_only=False,
            )
            if response.truncated:
                raise ToolError("arXiv response too large")
            papers = _parse_feed(response.content)
        except FetchError as exc:
            raise ToolError(f"arXiv request failed: {exc}") from None
        except ET.ParseError:
            raise ToolError("arXiv returned an unreadable response") from None
        if papers:
            break

    return json.dumps({"papers": papers, "total_found": len(papers)}, indent=2)


# ── Tool 2: APA Citation Formatter ───────────────────────────────────────────

_SUFFIXES = {"jr": "Jr.", "sr": "Sr.", "ii": "II", "iii": "III", "iv": "IV"}


def _apa_name(name: str) -> str:
    """'First Middle Last [Jr.]' or 'Last, First' -> 'Last, F. M., Jr.'."""
    pieces = [p.strip() for p in name.split(",") if p.strip()]
    suffix = ""
    if len(pieces) > 1 and pieces[-1].rstrip(".").lower() in _SUFFIXES:
        suffix = _SUFFIXES[pieces.pop().rstrip(".").lower()]
    if len(pieces) > 1:  # already "Last, First"
        last, given = pieces[0], " ".join(pieces[1:]).split()
    else:
        words = pieces[0].split() if pieces else []
        if len(words) > 1 and words[-1].rstrip(".").lower() in _SUFFIXES:
            suffix = _SUFFIXES[words.pop().rstrip(".").lower()]
        if not words:
            return ""
        last, given = words[-1], words[:-1]
    initials = " ".join(
        "-".join(f"{part[0]}." for part in word.split("-") if part) for word in given
    )
    return ", ".join(p for p in (last, initials, suffix) if p)


def _apa_authors(names: list[str]) -> str:
    if not names:
        return "Unknown Author"
    if len(names) == 1:
        return names[0]
    if len(names) > 20:  # APA 7: first 19, an ellipsis, then the last
        return f"{', '.join(names[:19])}, . . . {names[-1]}"
    return f"{', '.join(names[:-1])}, & {names[-1]}"


@mcp.tool()
def format_citation(
    title: str,
    authors: list[str],
    year: str = "",
    url: str = "",
    journal: str = "arXiv preprint",
    published: str = "",
) -> str:
    """
    Format a research paper into APA 7th edition citation style.

    Args:
        title:     Paper title
        authors:   List of author names (First Last format)
        year:      Publication year
        url:       Link to the paper
        journal:   Journal or preprint server name
        published: Publication date (YYYY-MM-DD), used when year is not given

    Returns:
        Formatted APA citation string
    """
    if isinstance(authors, str):  # one name, or several separated by ";" or " and "
        # Whitespace is collapsed first: splitting on \s+and\s+ is quadratic.
        authors = re.split(r";| and ", " ".join(authors.split()))
    if not isinstance(authors, list) or not all(isinstance(a, str) for a in authors):
        raise ToolError("authors must be a list of names")
    title = " ".join(str(title).split()).rstrip(".")
    if not title:
        raise ToolError("title is required")

    author_str = _apa_authors([n for n in (_apa_name(a) for a in authors) if n])
    year = str(year or "").strip() or str(published or "")[:4] or "n.d."
    end = "" if title.endswith(("?", "!")) else "."
    author_end = "" if author_str.endswith(".") else "."
    return f"{author_str}{author_end} ({year}). {title}{end} *{journal}*. {url}".strip()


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
