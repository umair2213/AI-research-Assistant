# Project Understanding

Audit date: 2026-12-29. Audited state: branch `new` at commit `10af84d` plus uncommitted changes (`agents/research_graph.py`, `main.py` modified; `.env.example` deleted).

## 1. Overview

A single-process Python application that takes a research topic, has an LLM agent gather material from web and academic sources, indexes it in a local vector store, and writes a Markdown report. The user can then edit the report by chatting, pasting links, or editing by hand. Two entry points: a Streamlit web UI and a CLI.

**Intended users** (from the README): the project is presented as a portfolio demonstration ("Skills Showcased for AI/ML Engineer Roles") that also calls itself "production-grade". No capacity, availability, multi-user or compliance requirements are documented anywhere. This audit treats "who may reach the web UI" as the main open assumption (section 15).

## 2. Technology stack

| Layer | Technology |
|---|---|
| Language | Python (devcontainer 3.11; audit ran on 3.12.3) |
| UI | Streamlit, custom CSS; `rich` for CLI |
| Orchestration | LangGraph `StateGraph`, `ToolNode` |
| LLM providers | OpenRouter (default), OpenAI, Gemini via `ChatOpenAI`; Anthropic via `ChatAnthropic` |
| Embeddings | Provider API; local MiniLM (ONNX) for Anthropic |
| Vector store | ChromaDB, persisted to `./chroma_db` |
| Retries | `tenacity` (transitive dependency) |
| External services | LLM APIs, Tavily, Brave Search, Wikipedia, arXiv, arbitrary web pages, LangSmith |
| MCP | FastMCP server (`fastmcp==3.2.4`) |

## 3. Important files

| File | Lines | Responsibility |
|---|---|---|
| `main.py` | 1093 | CLI, Streamlit UI, CSS (~355 lines), saved-chat persistence |
| `agents/research_graph.py` | 524 | Graph, nodes, routing, progress events, `run_research` |
| `agents/report_editor.py` | 157 | Chat-based report editing with link fetching |
| `config/llm.py` | 252 | Provider selection, keys, model and embedding factories |
| `config/logging_setup.py` | 208 | Redacting logger |
| `config/settings.py` | 54 | `.env` settings and LLM retry wrapper |
| `rag/retriever.py` | 139 | Chunking, ingestion, `rag_retriever` tool |
| `tools/custom_tools.py` | 166 | `web_scraper`, `text_summarizer`, `save_report` |
| `tools/builtin_tools.py` | 69 | Tavily and Wikipedia tools |
| `mcp_server/research_mcp_server.py` | 160 | MCP server: arXiv search, APA citation |
| `mcp_server/mcp_client.py` | 203 | LangChain wrappers; Brave REST call |
| `mcp_server/stdio_client_spike.py` | 91 | Standalone proof of concept, not imported |

Not part of the application: `brag-output/` (125 MB of promo video and frames, partly committed), `.agents/` (a third-party UI skill, committed), `skills-lock.json`.

## 4. Architecture

```mermaid
flowchart TD
  U[User] -->|topic| UI[Streamlit UI or CLI - main.py]
  UI -->|worker thread| RR[run_research]
  RR --> S[supervisor: one LLM call]
  S --> R[researcher: LLM with all tools]
  R -->|tool calls| T[tool_executor]
  T --> R
  R -->|no tool calls| B[rag_builder]
  B --> C[(ChromaDB on disk)]
  B --> W[reporter: LLM with RAG and custom tools]
  W -->|tool calls| RT[report_tool_executor]
  RT --> W
  W -->|no tool calls| E[report returned]
  E --> H[(sessions/history.json)]
  T --> X[Web pages, Tavily, Brave, Wikipedia, arXiv, LLM]
  RT --> C
  RT --> O[(output/*.md)]
  UI -->|edit instruction| ED[report_editor]
  ED -->|fetch links| X
  ED --> H
```

Both agent loops are bounded only by LangGraph's `recursion_limit=50` for the whole run.

The `mcp_client` does **not** speak MCP at run time: "local MCP" imports the server file and calls its functions directly, and "remote MCP" is a plain HTTPS request to Brave's REST API.

### Component responsibilities and dependencies

- **UI (`main.py`)** depends on `run_research`, `edit_report`, `config.llm`. Holds state in `st.session_state`; saved chats go to one JSON file next to the script.
- **Graph** depends on every tool module. A module-level global holds the progress callback.
- **Config** resolves provider and key per run through a `ContextVar`; a key typed in the sidebar overrides `.env`.
- **Tools** perform all network and file side effects. The LLM chooses their arguments.

## 5. Data stores ("database")

There is no relational database, so there are no schemas, foreign keys or migrations.

| Store | Contents | Scoping | Retention |
|---|---|---|---|
| `chroma_db/` | Text chunks with a `source` tag | One collection per embedding model; shared by all runs and users | Never cleared |
| `sessions/history.json` | Topic, report, activity log, edit chat, undo versions | One file for the whole installation | Last 50 chats |
| `output/` | Reports written by the `save_report` tool | Shared directory | Never cleared |
| `logs/app.log` | Redacted operational log | Shared | 5 MB x 3 |

## 6. API inventory

The application exposes no HTTP API of its own. Its interfaces are:

| Interface | Surface |
|---|---|
| Streamlit (port 8501) | Topic/edit chat input, provider/model/key sidebar, manual editor, download, saved chats |
| CLI | positional topic or `--topic` |
| MCP server (stdio) | tools `fetch_arxiv_papers`, `format_citation`; resource `info://server` |

## 7. Authentication and authorization

None. There are no users, logins, roles or tenants. Anyone who can reach the Streamlit port can run research with the operator's `.env` keys and read or delete all saved chats. JWT and similar topics are therefore not applicable; the question is whether an access gate is needed (it is for any shared deployment).

## 8. AI architecture

- Four LLM roles: supervisor (temperature 0), researcher (0), reporter (0.3, 8192 tokens), editor (0.2, 8192 tokens), plus the summarizer tool.
- Prompts are inline strings. The topic is interpolated into system prompts.
- RAG: recursive splitter (1000 chars, 150 overlap), top `MAX_RAG_CHUNKS` (8) similarity search, no metadata filtering.
- No model fallback. `settings.invoke_llm_with_retry` retries 5 times with exponential backoff.
- No evaluation dataset or output validation, except the `<summary>`/`<report>` parser in the editor.

## 9. External integrations

LLM and embedding APIs, Tavily, Brave, Wikipedia, arXiv (plain HTTP), arbitrary URLs through `web_scraper`, LangSmith tracing (enabled by environment variables; when on, prompts and outputs leave the machine).

## 10. Critical user workflows

1. Enter topic → research → report saved to sidebar history.
2. Edit report by instruction, optionally with links.
3. Edit manually, undo, download.
4. Reopen or delete saved chats.
5. CLI run.

## 11. Business rules found in code

Max 50 saved chats, 20 undo versions, 5 links per edit, 6000 characters per link, 8000 characters per scraped page, 10 s page timeout, a UI key is never written to disk or logs.

## 12. Background execution

No scheduled jobs or queues. Each UI research run starts one daemon thread; the Streamlit script thread polls a queue until the worker signals completion.

## 13. Existing testing and delivery infrastructure

No tests, no test configuration, no linter configuration, no CI/CD for the application (the only workflow file belongs to the vendored `.agents` skill), no Dockerfile, no lockfile. A devcontainer starts Streamlit with CORS and XSRF protection disabled.

## 14. Architectural risks identified before testing

These are hypotheses for the specialist agents to confirm or reject, not findings.

- Process-global state (progress callback, vector store cache) in a server that handles several browser sessions.
- One shared history file and vector store with no user separation.
- LLM-chosen arguments reach the network and the file system without validation.
- Loops and LLM calls without explicit time budgets.
- The documented architecture (MCP transports, `.env.example`) differs from the code.
- The local log shows recent real runs ending in `OpenAIRateLimitError` on the default free model.

## 15. Unknowns and assumptions

- **Deployment target unknown.** Assumption: severity is rated for both "single user on localhost" and "shared or internet-reachable", and stated per finding.
- **No traffic requirements.** Load profiles used in testing are assumptions and labelled as such.
- **Live provider behaviour is not tested.** Real keys were not used; model quality, real latency and cost are Not Tested.
- **Upstream repository** is a third-party remote; whether the current user owns it is unknown.
