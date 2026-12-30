# Functional Test Report

Tested through a real browser (Playwright, Chromium) and the real CLI with a fake LLM. Full steps and evidence: `evidence/D/REPORT.md`, `evidence/B/REPORT.md`.

| Feature | Normal path | Problems |
|---|---|---|
| Research from topic | Pass | F-06, F-07, F-12, F-24 |
| Progress display | Pass for one session | F-03, F-32 |
| Saved chats: save, reopen | Pass | F-08, F-09 |
| Delete all chats | Pass | F-31 |
| Chat edit, with and without links | Pass | F-15, F-29, F-45 |
| Manual edit, undo (20 versions) | Pass | F-30; unsaved draft discarded silently |
| Download | Pass, bytes match | |
| Provider, model, key sidebar | Pass (OpenAI-compatible) | F-14; switching provider clears typed values |
| Suggestions, blank input, double click | Pass | |
| Unicode, right-to-left, emoji topics | Pass | 200,000-character topic accepted with no limit |
| Refresh or Stop during a run | **Fail** | F-28 |
| Error states | Partial | F-11; no retry button, topic lost |
| CLI positional, `--topic`, `-t`, empty prompt | Pass | F-34, F-35, F-36 |
| MCP server over stdio | Pass | weak error handling (F-47) |
| arXiv search | **Fail** | F-22 |
| Tavily, Brave live | Blocked | no test keys |
| Anthropic path | **Fail** with default model | F-14; local embeddings not tested |

**Missing features users would expect:** cancel, retry, delete or rename one chat, confirmation before deleting, asking a question about a report without editing it, seeing what an edit changed.
