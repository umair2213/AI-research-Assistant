# QA Execution Report

Full evidence: `qa/QA1_REPORT.md` (functional, browser, CLI, fresh install) and `qa/QA2_REPORT.md` (security, failures, concurrency, performance; three rounds).

| Check | Result |
|---|---|
| Items in scope (40) | 40 passed against a fake model |
| `tests/` | 129 passed on Python 3.11.11 and 3.12.3 |
| Line and branch coverage | 85 % (measured by QA 1, before the N5-N9 fixes) |
| `ruff --select F,E9` | clean |
| Fresh install from `requirements.lock` (3.11) | works |

## Not verified

- Real chat and embedding providers (OpenRouter, OpenAI, Gemini, Anthropic), so also report quality.
- Tavily, Brave, LangSmith. arXiv was checked with two live queries only.
- Whether a real model resists injected page text.
- A real reverse proxy, the devcontainer, Windows, macOS, real phones, browsers other than Chromium.
- Long-running or heavy multi-user load.
