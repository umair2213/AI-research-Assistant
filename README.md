# 🧠 AI Research Assistant

> A production-grade **multi-agent AI system** that autonomously researches any topic, retrieves academic papers, and generates comprehensive structured reports — powered by **LangGraph**, **LangChain**, **RAG**, custom tools, and **MCP servers**. Featuring a beautiful, real-time **Streamlit Web UI** for live agent activity tracking.

---

## 🎯 What This Project Demonstrates

| Skill                 | Implementation                                                                |
| --------------------- | ----------------------------------------------------------------------------- |
| **LangGraph**         | Multi-node StateGraph with conditional routing between 4 specialised agents   |
| **LangChain**         | Tool binding, prompt templates, output parsers, chat models                   |
| **RAG Pipeline**      | OpenRouter-compatible embeddings → ChromaDB vector store → semantic retrieval |
| **Custom Tools**      | 3 custom `BaseTool` subclasses (WebScraper, Summarizer, ReportSaver)          |
| **Built-in Tools**    | Tavily real-time search,  lookup                                     |
| **Custom MCP Server** | FastMCP server exposing ArXiv search + APA citation formatter                 |
| **Remote MCP Server** | Brave Search API via remote MCP (HTTP/SSE transport)                          |
| **Agentic Patterns**  | ReAct loop, tool-use cycles, supervisor routing, state management             |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    LangGraph StateGraph                  │
│                                                         │
│  ┌──────────┐   ┌────────────┐   ┌──────────────────┐  │
│  │Supervisor│──▶│ Researcher │──▶│   RAG Builder    │  │
│  │ (router) │   │ (ReAct     │   │ (ChromaDB ingest)│  │
│  └──────────┘   │  loop)     │   └────────┬─────────┘  │
│                 └────────────┘            │             │
│                      │                   ▼             │
│                      │            ┌──────────────┐     │
│                      │            │   Reporter   │──▶ END
│                 ┌────┴────┐       │ (RAG + write)│     │
│                 │  Tool   │       └──────────────┘     │
│                 │Executor │                             │
│                 └─────────┘                             │
└─────────────────────────────────────────────────────────┘

Tool Ecosystem:
├── Built-in Tools (LangChain)
│   ├── TavilySearchResults  — real-time web search
│   └── QueryRun    — encyclopaedic lookups
├── Custom Tools (tools/)
│   ├── WebScraperTool       — fetches & cleans web pages
│   ├── TextSummarizerTool   — LLM-powered summarisation
│   └── SaveReportTool       — writes report to disk
├── RAG Tool (rag/)
│   └── RAGRetrieverTool     — semantic vector search
└── MCP Tools (mcp_server/)
    ├── LOCAL  MCP Server    — ArXiv search + APA citations
    └── REMOTE MCP Server    — Brave Search (HTTP/SSE)
```

---

## 🚀 Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/yourusername/ai-research-assistant.git
cd ai-research-assistant
pip install -r requirements.txt
```

### 2. Configure API Keys

```bash
cp .env.example .env
# Edit .env and add your API keys:
# - OPENROUTER_API_KEY    (preferred for OpenRouter models)
# - OPENAI_API_KEY        (optional compatibility fallback)
# - TAVILY_API_KEY        (free at tavily.com — highly recommended)
# - LANGCHAIN_API_KEY     (optional, for LangSmith tracing & observability)
# - BRAVE_API_KEY         (free at brave.com/search/api — optional, for remote MCP)
```

### 3. Run a Research Query

```bash
# 🌟 Recommended: Streamlit Web UI with live agent tracking
streamlit run main.py

# CLI Interactive mode
python main.py

# CLI Direct topic
python main.py "LangGraph multi-agent systems"
python main.py --topic "Retrieval-Augmented Generation vs fine-tuning"
```

### 4. Run the MCP Server Standalone

```bash
# Start the custom MCP server (used by Claude Desktop, etc.)
python mcp_server/research_mcp_server.py
```

---

## 📁 Project Structure

```
ai-research-assistant/
├── main.py                          # Streamlit Web UI & CLI entry point
├── requirements.txt
├── .env.example
│
├── config/
│   └── settings.py                  # Centralised config from .env
│
├── agents/
│   └── research_graph.py            # ⭐ LangGraph StateGraph (core)
│       ├── ResearchState            # Shared state TypedDict
│       ├── supervisor_node()        # Orchestration & routing
│       ├── researcher_node()        # ReAct agent with all tools
│       ├── rag_builder_node()       # ChromaDB ingestion
│       └── reporter_node()          # RAG-grounded report writer
│
├── tools/
│   ├── custom_tools.py              # ⭐ Custom LangChain BaseTool subclasses
│   │   ├── WebScraperTool           # Fetches & cleans web pages
│   │   ├── TextSummarizerTool       # LLM summarisation tool
│   │   └── SaveReportTool           # Saves report to disk
│   └── builtin_tools.py             # Tavily + 
│
├── rag/
│   └── retriever.py                 # ⭐ Full RAG pipeline
│       ├── DocumentIngester         # Chunking → ChromaDB
│       └── RAGRetrieverTool         # Semantic search tool
│
├── mcp_server/
│   ├── research_mcp_server.py       # ⭐ Custom FastMCP server
│   │   ├── fetch_arxiv_papers()     # ArXiv academic search
│   │   └── format_citation()        # APA citation formatter
│   └── mcp_client.py                # ⭐ MCP ↔ LangChain bridge
│       ├── get_local_mcp_tools()    # Connects to local MCP server
│       └── get_remote_mcp_tools()   # Connects to Brave Search MCP
│
└── output/                          # Generated reports (auto-created)
```

---

## 🔧 Key Concepts Implemented

### LangGraph StateGraph
The entire workflow is a **directed graph** where each node is an agent. State flows between nodes, with conditional routing determined by the `phase` field. The `ToolNode` creates automatic tool-call execution loops.

```python
graph.add_conditional_edges("researcher", route_after_researcher)
# → routes to "tool_executor" if tools were called
# → routes to "rag_builder" if research is complete
```

### Custom MCP Server
Built with **FastMCP** — the same protocol used by Claude Desktop:

```python
@mcp.tool()
def fetch_arxiv_papers(query: str, max_results: int = 5) -> str:
    """Search ArXiv for recent papers."""
    ...

mcp.run(transport="stdio")  # stdio or SSE transport
```

### RAG Pipeline
```python
# Ingest web content
ingester = DocumentIngester()
ingester.ingest(scraped_text, source="https://example.com")

# Semantic retrieval at report time
results = vector_store.similarity_search(query, k=8)
```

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

## 📊 Example Output

```text
*Note: The project includes a highly responsive **Streamlit Web UI** that displays live, step-by-step agent actions, tool calls, and pipeline phases as they occur. Below is an example of the CLI output:*

```text
🧠 AI RESEARCH ASSISTANT 🔬
Powered by: LangGraph • LangChain • RAG • Custom Tools • MCP Servers

▶ Starting research on: LangGraph multi-agent systems

Pipeline: Supervisor → Researcher (web + ArXiv +  + Brave MCP) → RAG Indexer → Reporter

🔎 Researching...
✅ Research complete! (47.3s)

═══════════════ Research Report ════════════════

# LangGraph Multi-Agent Systems Research Report

## Executive Summary
LangGraph is a framework built on LangChain that enables...

## Key Findings
- LangGraph uses a StateGraph abstraction...
[Full structured report saved to ./output/]
```

---

## 🛠️ Technologies & Dependencies

| Package            | Purpose                            |
| ------------------ | ---------------------------------- |
| `langgraph`        | Multi-agent workflow orchestration |
| `langchain`        | LLM chains, tools, prompts         |
| `langchain-openai` | GPT-4o-mini integration            |
| `langchain-chroma` | ChromaDB vector store integration  |
| `chromadb`         | Local vector database              |
| `fastmcp`          | Custom MCP server framework        |
| `mcp`              | Model Context Protocol SDK         |
| `tavily-python`    | Real-time web search               |
| `beautifulsoup4`   | HTML scraping & cleaning           |
| `streamlit`        | Interactive Web UI with live tracking|
| `langsmith`        | Agent observability & tracing      |
| `rich`             | Beautiful terminal UI              |

---

## 🔌 MCP Server Integration

This project includes a **production-ready MCP server** that can be connected to Claude Desktop or any MCP-compatible client:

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

## 🧪 Testing Individual Components

```bash
# Test custom tools only
python -c "from tools.custom_tools import WebScraperTool; print(WebScraperTool()._run('https://python.org')[:200])"

# Test RAG ingestion
python -c "from rag.retriever import DocumentIngester; d = DocumentIngester(); print(d.ingest('Test content about LangGraph', 'test'))"

# Test MCP server tools directly
python -c "from mcp_server.mcp_client import get_local_mcp_tools; tools = get_local_mcp_tools(); print(tools[0].run('LangGraph'))"
```

---

## 📈 Skills Showcased for AI/ML Engineer Roles

- ✅ **Agentic AI** — multi-agent orchestration with LangGraph
- ✅ **LangChain** — tools, chains, prompts, models
- ✅ **RAG** — full pipeline from chunking to retrieval
- ✅ **MCP Protocol** — building and consuming MCP servers
- ✅ **Tool Development** — custom BaseTool subclasses with Pydantic
- ✅ **Vector Databases** — ChromaDB for semantic search
- ✅ **API Integration** — OpenAI, Tavily, Brave, ArXiv
- ✅ **Clean Architecture** — modular, typed, documented Python

---

## 📝 License

MIT License — feel free to fork, extend, and make it your own.

---

*Built to demonstrate production-grade AI engineering skills. Questions or feedback? Open an issue!*
