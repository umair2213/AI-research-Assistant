# Master Issue Inventory

Source reports: `audit/FINAL_AUDIT_REPORT.md` (register), `audit/evidence/<letter>/REPORT.md` (description, root cause, reproduction, proposed fix, per source ID), `audit/evidence/V/REPORT.md` (validator verdicts and duplicate consolidation). `#` is the number used with the project owner. All duplicates were already merged in the audit; the merged source IDs are listed in the register.

Current status of each issue is in `IMPLEMENTATION_PROGRESS.md`; reviewed solutions in `SOLUTION_REVIEW.md`.

| # | ID | Title | Category | Priority | Files | Depends on | Verification |
|---|---|---|---|---|---|---|---|
| 1 | F-01 | No access control, open bind | Security | P0 | main.py, .streamlit/config.toml | 33 | loopback bind; password gate |
| 2 | F-48 | Rate limit / quota failures | Reliability | P1 | config/settings.py, config/llm.py | 15 | 4 requests then clear stop |
| 3 | F-06 | Tool error aborts run; tool loops | Reliability | P1 | agents/research_graph.py | 16 | fault injection |
| 4 | F-07 | Unsafe save filename | Security | P1 | tools/ | | `/`, `..` cases |
| 5 | F-12 | Report replaced, empty or truncated | Functional | P1 | agents/research_graph.py | 20 | scripted model |
| 6 | F-14 | Anthropic temperature | Functional | P1 | config/llm.py | 20 | payload check |
| 7 | F-22 | arXiv returns unrelated papers | Functional | P1 | mcp_server/ | | query terms; live arXiv |
| 8 | F-02 | API key cached across users | Security | P1 | rag/retriever.py | | two keys |
| 9 | F-03 | Progress events cross sessions | Security | P1 | agents/research_graph.py | | concurrent runs |
| 10 | F-04 | Research data shared across runs | Security | P1 | rag/retriever.py, agents/ | | two runs |
| 11 | F-08 | Tabs overwrite chat history | Data integrity | P1 | main.py, storage/ | | two sessions |
| 12 | F-16 | SSRF | Security | P1 | tools/ | | loopback, redirect, private |
| 13 | F-17 | Prompt injection surface | Security | P1 | agents/, tools/ | 4, 12 | tool allow-list; hidden text |
| 14 | F-10 | No timeouts or deadline | Reliability | P2 | config/, agents/, tools/ | | hanging fakes |
| 15 | F-11 | Stacked retries, raw errors | Reliability | P2 | config/settings.py, config/llm.py | | attempt counts |
| 16 | F-24 | Loop limit discards work | Reliability | P2 | agents/ | | looping model |
| 17 | F-25 | History never trimmed | Performance | P2 | agents/ | 10 | request size |
| 18 | F-26 | Malformed tool call skipped | Reliability | P2 | agents/ | | broken JSON |
| 19 | F-27 | Success with no sources | AI reliability | P2 | agents/ | | all-fail run |
| 20 | F-13 | List content breaks UI | Functional | P2 | agents/, main.py | | block content |
| 21 | F-15 | Truncated edit accepted | Data integrity | P2 | agents/report_editor.py | | missing tag |
| 22 | F-05 | Junk and duplicates indexed, no URL | AI reliability | P2 | agents/, rag/ | 10 | chunk inspection |
| 23 | F-09 | Fragile history file | Data integrity | P2 | storage/ | 11 | corrupt input |
| 24 | F-23 | Concurrent start race | Reliability | P2 | rag/retriever.py | 8, 9, 10, 11 | two cold runs |
| 25 | F-28 | Stop or refresh loses run | Functional | P2 | main.py | 9 | browser |
| 26 | F-29 | Click discards edit | UX | P2 | main.py | 25 | browser |
| 27 | F-31 | Delete without confirm, data stays | UX, privacy | P2 | main.py, storage/ | 11 | browser, files |
| 28 | F-32 | Log does not follow progress | UX | P3 | main.py | | browser |
| 29 | F-20 | Unbounded download | Performance | P2 | tools/ | 12 | large and slow pages |
| 30 | F-18 | Remote images auto-load | Security | P2 | main.py | | canary |
| 31 | F-19 | Devcontainer disables protections | Security | P2 | .devcontainer/ | | config check |
| 32 | F-21 | Tracing on while logged off | Privacy | P2 | main.py | | variable matrix |
| 33 | F-37 | Theme file git-ignored | Deployment | P2 | .gitignore | | git check-ignore |
| 34 | F-38 | No config validation | Reliability | P2 | config/ | | bad values |
| 35 | F-42 | No tests or CI | Quality | P3 | tests | | **Deferred (CI): not requested by owner** |
| 36 | F-30, F-33 | Save button; mobile sidebar | UX | P3 | main.py | | browser |
| 37 | F-34, F-35, F-36 | CLI messages, markup, arguments | UX | P3 | main.py | 5 | CLI cases |
| 38 | F-45 | Link parsing | Functional | P3 | agents/report_editor.py | | unit |
| 39 | F-40, F-41 | Dependencies | Supply chain | P3 | requirements | | clean install, pip-audit |
| 40 | F-39, F-44 | Redaction; plain HTTP | Security | P3 | config/logging_setup.py, tools/, mcp_server/ | | unit |
| 41 | F-43, F-46, F-47 | Docs, dead supervisor call, minor | Quality | P3 | README, several | | review |
