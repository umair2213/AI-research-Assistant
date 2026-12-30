# AI Research Assistant

> A **multi-agent AI system** that autonomously researches any topic, retrieves academic papers, and generates comprehensive structured reports — powered by **LangGraph**, **LangChain**, **RAG**, custom tools, and **MCP servers**. Featuring a beautiful, real-time **Streamlit Web UI** for live agent activity tracking.

---

## What This Project Demonstrates

| Skill                 | Implementation                                                                |
| --------------------- | ----------------------------------------------------------------------------- |
| **LangGraph**         | StateGraph: researcher, RAG builder, reporter, with bounded tool loops        |
| **LangChain**         | Tool binding, chat models                                                     |
| **RAG Pipeline**      | Embeddings → per-run in-memory ChromaDB collection → semantic retrieval       |
| **Custom Tools**      | `web_scraper`, `text_summarizer`, `rag_retriever`                             |
| **Search Tools**      | Tavily (with key), Wikipedia, ArXiv, Brave (with key)                         |
| **MCP Server**        | FastMCP server exposing ArXiv search and a citation formatter                 |
| **Agentic Patterns**  | ReAct loop, tool-use cycles, state management                                 |

---

## Architecture

```
Researcher (LLM + read-only tools) ⇄ tool loop
        │
        ▼
RAG Builder (successful sources only, with URLs)
        │
        ▼
Reporter (LLM + rag_retriever) ──▶ report, saved by the app to ./output/
```

The app calls the MCP server's functions directly; it does not connect over the MCP protocol.
Brave Search is a plain HTTPS request. The server file itself is a standard MCP server.

---

## Quick Start

### 1. Clone & Install

Python 3.11 or newer.

```bash
git clone https://github.com/umair2213/AI-research-Assistant.git
cd AI-research-Assistant
pip install -r requirements.lock      # tested versions; requirements.txt lists direct dependencies
```

### 2. Configure

Create a `.env` file in the project folder:

```bash
# One LLM key is required
OPENROUTER_API_KEY=      # or OPENAI_API_KEY / GEMINI_API_KEY / ANTHROPIC_API_KEY
LLM_PROVIDER=            # optional: openrouter, openai, gemini, anthropic
LLM_MODEL=               # optional
EMBEDDING_MODEL=         # optional, only with LLM_PROVIDER

TAVILY_API_KEY=          # optional web search (tavily.com)
BRAVE_API_KEY=           # optional web search

APP_PASSWORD=            # optional password for the web UI
LANGCHAIN_TRACING_V2=false   # true + LANGCHAIN_API_KEY sends prompts and outputs to LangSmith

LOG_LEVEL=INFO
LOG_TO_FILE=true

# Limits (defaults shown)
LLM_TIMEOUT=90
REPORT_TIMEOUT=180
WEB_TIMEOUT=20
RUN_TIMEOUT=600
MAX_RESEARCH_ROUNDS=8
MAX_REPORT_ROUNDS=5
MAX_SEARCH_RESULTS=5
MAX_RAG_CHUNKS=8
```

Free models are often rate limited. A request is retried 3 times, then the run stops with a message.

### 3. Run a Research Query

```bash
# Recommended: Streamlit Web UI with live agent tracking
streamlit run main.py

# CLI Interactive mode
python main.py

# CLI Direct topic
python main.py "LangGraph multi-agent systems"
python main.py --topic "Retrieval-Augmented Generation vs fine-tuning"
```

### Access and data

- The web UI listens on `127.0.0.1` only. To share it, set `APP_PASSWORD` first, then run
  `streamlit run main.py --server.address 0.0.0.0`. There are no user accounts: everyone with the
  password sees all saved chats.
- Saved chats are in `sessions/history.db` (an older `history.json` is imported once). Reports are in `output/`.
- "Delete all chats" removes the chats and their report files.
- A research run survives a page refresh, but not a server restart.
- The web scraper refuses private and local addresses and does not use HTTP proxies.

### 4. Run the MCP Server Standalone

```bash
# Start the custom MCP server (used by Claude Desktop, etc.)
python mcp_server/research_mcp_server.py
```

---

## Project Structure

```
main.py                  Streamlit UI and CLI
app/                     background jobs, password gate, safe rendering
storage/history.py       saved chats (SQLite)
agents/                  research graph, tool loop, source collection, report editor
config/                  providers, settings, retries and time limits, errors, logging
rag/retriever.py         chunking and per-run vector collection
tools/                   web, search and summary tools, safe HTTP fetching
mcp_server/              MCP server and its in-app wrappers
```

---

## Key Concepts Implemented

### LangGraph StateGraph
Three nodes run in order. The researcher and reporter each have a tool loop with a round limit; when it is
reached the model must answer with what it has.

### Custom MCP Server
Built with **FastMCP** — the same protocol used by Claude Desktop:

```python
@mcp.tool()
def fetch_arxiv_papers(query: str, max_results: int = 5) -> str:
    """Search ArXiv for recent papers."""
    ...

mcp.run(transport="stdio")
```

### RAG Pipeline
Each run indexes its own successful sources in a temporary in-memory collection, which is deleted when
the run ends.

### Custom LangChain Tool
```python
class WebScraperTool(BaseTool):
    name = "web_scraper"
    args_schema = WebScraperInput  # Pydantic validation

    def _run(self, url: str) -> str:
        # fetch, parse, clean HTML...
        return clean_text
```

---

## Example Output

```text
*Note: The project includes a highly responsive **Streamlit Web UI** that displays live, step-by-step agent actions, tool calls, and pipeline phases as they occur. Below is an example of the CLI output:*

```text
AI RESEARCH ASSISTANT 
Powered by: LangGraph • LangChain • RAG • Custom Tools • MCP Servers

Starting research on: LangGraph multi-agent systems

Pipeline: Researcher (web + ArXiv + Brave MCP) → RAG Indexer → Reporter

Researching...
Research complete! (47.3s)

═══════════════ Research Report ════════════════

# LangGraph Multi-Agent Systems Research Report

## Executive Summary
LangGraph is a framework built on LangChain that enables...

## Key Findings
- LangGraph uses a StateGraph abstraction...
[Full structured report saved to ./output/]
```

---

## Technologies & Dependencies

| Package            | Purpose                            |
| ------------------ | ---------------------------------- |
| `langgraph`        | Workflow orchestration             |
| `langchain`        | Chat models and tools              |
| `chromadb`         | Vector store                       |
| `fastmcp`          | MCP server framework               |
| `streamlit`        | Web UI                             |
| `langsmith`        | Optional tracing                   |
| `rich`             | Terminal UI                        |

---

## MCP Server Integration

This project includes an **MCP server** that can be connected to Claude Desktop or any MCP-compatible client:

```json
// Claude Desktop config (~/.claude/claude_desktop_config.json)
{
  "mcpServers": {
    "research-assistant": {
      "command": "python",
      "args": ["/path/to/ai-research-assistant/mcp_server/research_mcp_server.py"]
    }
  }
}
```

Available MCP tools:
- `fetch_arxiv_papers` – search academic papers
- `format_citation` – generate APA citations

---

## Testing

```bash
pip install pytest pytest-timeout
python -m pytest tests          # offline, uses a fake LLM, never reads .env
```

---

## Skills Showcased for AI/ML Engineer Roles

- **Agentic AI** — multi-agent orchestration with LangGraph
- **LangChain** — tools, chains, prompts, models
- **RAG** — full pipeline from chunking to retrieval
- **MCP Protocol** — building and consuming MCP servers
- **Tool Development** — custom BaseTool subclasses with Pydantic
- **Vector Databases** — ChromaDB for semantic search
- **API Integration** — OpenAI, Tavily, Brave, ArXiv
- **Clean Architecture** — modular, typed, documented Python

---

## License

MIT License — feel free to fork, extend, and make it your own.

---

*Built to demonstrate AI engineering skills. Questions or feedback? Open an issue!*
