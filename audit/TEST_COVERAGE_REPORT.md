# Test Coverage Report

## Before this audit

No tests, test configuration or CI.

## Added by this audit

`audit/tests/`: 23 offline tests with a fake LLM. They never load `.env`.

```
pip install pytest pytest-cov pytest-timeout      # in the project's virtual environment
PYTHONDONTWRITEBYTECODE=1 python -m pytest audit/tests -p no:cacheprovider
```

Result on 2026-12-29: **8 passed, 15 expected failures.** Each expected failure was also run with `--runxfail` to check that it fails for the stated reason.

| Module | Line coverage |
|---|---|
| `rag/retriever.py` | 98% |
| `config/settings.py` | 100% |
| `agents/research_graph.py` | 92% |
| `config/llm.py`, `config/logging_setup.py` | 88% |
| `tools/custom_tools.py` | 80% |
| `agents/report_editor.py` | 74% |
| `tools/builtin_tools.py` | 61% |
| `mcp_server/research_mcp_server.py` | 42% |
| `mcp_server/mcp_client.py` | 35% |
| `main.py` | 15% |
| `mcp_server/stdio_client_spike.py` | 0% |
| **Total** | **54%** |

Coverage shows lines executed, not correctness. Many executed lines belong to tests that currently fail.

## Still uncovered

Streamlit UI flows (add `AppTest` cases), CLI, Tavily and Brave wrappers, MCP protocol, editor link fetching, live model evaluation, load tests.

The specialists' one-off scripts are kept in `evidence/` for reference. They point at scratchpad paths and are not a maintained suite.
