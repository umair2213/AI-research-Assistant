# Code Quality Report

Tools: ruff, mypy, vulture, radon; triaged. Evidence: `evidence/E/REPORT.md`.

## Good

Clear module split outside `main.py`; a deliberate redacting logger; per-run LLM config with `ContextVar`; radon maintainability grade A for all files.

## Problems that matter

| Problem | Where |
|---|---|
| Global mutable state, root of F-02 and F-03 | `agents/research_graph.py`, `rag/retriever.py` |
| UI, persistence, CLI and about 350 lines of CSS in one 1,093-line file; `streamlit_app` complexity 64 | `main.py` |
| Duplicated tool-call preview loop | researcher and reporter nodes |
| Unused imports `subprocess`, `sys`; unused `_ls_client` and `Settings.LANGCHAIN_TRACING_V2` | `mcp_client.py`, `main.py`, `settings.py` |
| Spike script shipped with the app; dead Tavily fallback | `mcp_server/`, `tools/builtin_tools.py` |
| "MCP client" that does not use MCP | `mcp_server/mcp_client.py` |
| Wrong return annotation on `build_research_graph` | `research_graph.py` |
| CSS selectors that match nothing on the installed Streamlit | `main.py` |

Most of the 35 mypy errors are library stub noise, and most ruff items are line length or typing style.

## Dependencies (F-40)

No lockfile. `streamlit>=1.25.0` is wrong: 1.45.0 fails with a `TypeError`. `tavily-python` and `tiktoken` are not imported; `tenacity` and `langchain-core` are used but not declared. `langchain-community` is being sunset.

## Repository hygiene

About 130 MB of promo video and frames is tracked (most of the files in the repository), a third-party agent skill is vendored, and the README says MIT but there is no LICENSE file. Nothing was deleted; removing media from history needs the repository owner's decision.
