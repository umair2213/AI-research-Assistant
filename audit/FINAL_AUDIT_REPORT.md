# Final Audit Report

**Project:** AI Research Assistant. **Date:** 2026-12-29. **State audited:** branch `new`, commit `10af84d` plus uncommitted changes.

## Verdict: NOT READY

- **Shared or internet-reachable use:** not ready. 1 Critical and 11 High findings.
- **One trusted user on localhost:** needs major improvements. No Critical, 5 High (lost or wrong results).

## How findings were established

Five specialists tested an isolated copy against a fake OpenAI-compatible LLM; a sixth, independent validator re-tested with its own scripts. Of 47 unique root causes: 29 confirmed, 11 confirmed with a correction, 7 not re-run, none failed to reproduce. F-48 was added by the lead from the local log.

**Not tested:** live LLM, embedding, Tavily, Brave and LangSmith services; model quality, hallucination rate, latency and cost; how often real models produce the outputs that trigger F-07, F-12, F-15, F-17 and F-24; real browser delivery of F-19; devcontainer build; Firefox, Safari, real phones, screen readers; Windows and macOS.

**Where details live:** each finding lists the specialist IDs it merges. Expected and actual behaviour, reproduction steps, evidence and root cause are in `evidence/<letter>/REPORT.md` under that ID; the validator's observation and verdict are in `evidence/V/REPORT.md` under the F-number. Where their severities differ, this table (the validator's) is authoritative.

## Assessment by category

| Category | Rating | Main reason |
|---|---|---|
| Architecture | Needs major improvements | Process-global state in a multi-session server (F-02, F-03, F-04) |
| Functionality | Needs major improvements | Reports lost or replaced (F-06, F-07, F-12); arXiv returns unrelated papers (F-22) |
| Security | Not ready | No access control (F-01), SSRF (F-16), cross-user data (F-02 to F-04) |
| Frontend | Needs major improvements | Chats lost across tabs (F-08); runs and edits lost by ordinary clicks (F-28, F-29) |
| Backend | Needs major improvements | No tool error handling, timeouts or budgets (F-06, F-10, F-24) |
| Database (file and vector stores) | Needs major improvements | No scoping, retention or safe writes (F-04, F-08, F-09) |
| AI reliability | Needs major improvements | No output validation or model fallback (F-12, F-27) |
| Performance | Needs minor improvements | Low overhead; memory spike on large pages (F-20) |
| Scalability | Not ready for multi-user | Shared stores and globals; no limits |
| Observability | Needs major improvements | Exception class only, no token or cost data (F-39) |
| Maintainability | Needs major improvements | No tests or CI (F-42); 1,093-line `main.py` |
| User experience | Needs major improvements | No cancel or retry; raw errors (F-11, F-28) |
| Deployment readiness | Not ready | No deployment definition, lockfile or startup validation (F-38, F-40) |

## What works

- The full pipeline, editing, undo, download and saved-chat reopen work on the normal path.
- No script execution from report, log or topic content.
- No secrets found by pattern scan of git history on all branches; a UI-typed key was not found in history, logs or the vector store.
- Unknown tool names and invalid tool arguments are handled and the run completes.
- About 0.16 s overhead per run; 16 concurrent runs succeeded on a warm process; no thread or file-handle leak over 100 runs.
- A fresh clone and fresh environment installs and runs; the standalone MCP server works with a real client.

## Findings register

Severity is **shared / local**. Verdict: C confirmed, CC confirmed with correction, U not re-run.

### Critical and High

| ID | Sev | V | Finding | Location | Fix | Validation test | Sources |
|---|---|---|---|---|---|---|---|
| F-01 | Critical / Medium | C | No authentication; listens on all interfaces by default | `main.py:590`, `.streamlit/config.toml` | Bind `127.0.0.1`; put authentication in front for shared use | `ss -ltn` shows loopback only; anonymous access refused | A-01 |
| F-02 | High / Low | C | First caller's API key is cached in the vector store and pays for later users' embeddings | `rag/retriever.py:36-49` | Cache the Chroma client only; build embeddings per run | `test_vector_store_uses_the_callers_key` | A-07, C-01, E-01 |
| F-03 | High / Low | CC | One global progress callback sends a session's topic and model text to another | `agents/research_graph.py:42, 506-524` | `ContextVar` or graph config | `test_concurrent_runs_get_only_their_own_events` | A-09, B-13, D-01, E-02 |
| F-04 | High / Medium | CC | One never-cleared vector collection for all users and topics | `rag/retriever.py:42-48, 117` | Collection or filter per run | `test_second_run_does_not_retrieve_first_runs_text` | A-08, B-12, C-03, E-10 |
| F-06 | High / High | C | Any tool or ingestion exception aborts the run; all research lost | `agents/research_graph.py:273-286, 448-451` | `handle_tool_errors`; continue without RAG | Inject Wikipedia, embedding and disk faults; run still returns a report | B-03, B-10, C-05 |
| F-07 | High / High | CC | Topic used unsanitised in the save filename: `CI/CD` crashes the run; `../` writes outside `output/` | `tools/custom_tools.py:141-148` | Slugify, check resolved path, never let saving be fatal | `test_save_report_*` | A-04, A-05, C-04, E-04 |
| F-08 | High / Medium | C | Each tab rewrites history from its stale copy: chats lost, deleted chats return | `main.py:621, 692-695, 924-952` | SQLite, or locked reload-merge-write by chat id | Two sessions: both chats survive, deletions stay | C-06, D-02, E-03 |
| F-12 | High / High | CC | Last message becomes the report: "I saved it", empty or truncated text reported as success | `agents/research_graph.py:390` | Save in code; validate content and `finish_reason` | `test_save_then_confirm_keeps_full_report`, `test_empty_answer_is_an_error` | B-02, B-06, D-07, D-13 |
| F-14 | High / High (Anthropic) | C | Default Anthropic model rejects the app's `temperature`: every run fails | `config/llm.py:196-201` | Omit `temperature` for Anthropic | `test_default_anthropic_model_accepts_app_temperature` | B-01 |
| F-16 | High / Medium | C | SSRF: agent and editor fetch internal addresses | `tools/custom_tools.py:68` | Block non-public addresses on every redirect hop | `test_scraper_refuses_loopback` plus redirect cases | A-02 |
| F-17 | High / Medium | CC | Web text reaches a model holding side-effect tools with no boundary (mechanics only; composite of other findings) | `agents/research_graph.py:448` | Fewer tools per role; mark content untrusted | Injection test set on a real model | A-03 |
| F-22 | High / High | CC | arXiv search returns unrelated newest papers (OR semantics plus date sort; 0 of 5 relevant) | `mcp_server/research_mcp_server.py:49-55` | `AND` terms, sort by relevance | `test_arxiv_query_requires_all_terms` | C-02 |
| F-48 | High / High | Log only | All 4 research runs in the local `logs/app.log` failed with `OpenAIRateLimitError` on the default free model; none completed. Cause not isolated; not reproduced live. Retries (F-11) add to quota use | `config/llm.py:46` | Choose a model or plan with adequate quota; fail fast with a clear message | One complete live run | Lead |

### Medium

| ID | Sev | V | Finding | Location | Fix | Validation test | Sources |
|---|---|---|---|---|---|---|---|
| F-05 | M / M | C | Ingests every long message, including errors and model prose; duplicates; no URL kept | `research_graph.py:278-286` | Ingest successful source results only; hash ids; store URL | Repeat run leaves chunk count unchanged | C-09, C-10, E-10, B-11 |
| F-09 | M / L | C | Corrupt history read as empty then overwritten; shared temp file; errors swallowed | `main.py:534-551` | Back up bad file; unique temp file; report errors | `test_corrupt_history_is_preserved` | C-07, C-08, D-10, E-13 |
| F-10 | M / M | C | No timeout on LLM, embedding or Wikipedia calls; no run deadline | `config/llm.py:193-244` | Explicit timeouts and run budget | Hanging fake fails within budget | B-04, C-12, E-06 |
| F-11 | M / M | C | Up to 15 requests per failing call; permanent errors retried; raw error text | `config/settings.py:35-51` | One retry layer, transient errors only | 401 makes one request | B-05, D-12, E-08 |
| F-13 | M / M (High once F-14 is fixed) | CC | List-shaped content gives blank report and UI crash, saved to history | `research_graph.py:390`, `main.py:908-972` | Normalise content to text | Multi-block response renders | B-07 |
| F-15 | M / M | C | Editor accepts truncated output and overwrites report (undo exists) | `agents/report_editor.py:75-81` | Require closing tag and `finish_reason=stop` | `test_editor_rejects_truncated_output` | B-08, D-03 |
| F-18 | M / M | C | Remote images in model or saved text load automatically | `main.py:514, 679, 983, 1030` | Strip or proxy remote images | Canary receives no request | A-06 |
| F-19 | M / M | CC | Cross-origin websocket accepted with devcontainer flags or rebound host | `.devcontainer/devcontainer.json:22` | Remove flags; set allowed hosts | Forged origin and host refused | A-10, E-23 |
| F-20 | M / L | C | Fetch has no size cap or total deadline | `tools/custom_tools.py:68-80` | Stream with byte cap and deadline | 200 MB page bounded | A-11, E-14 |
| F-21 | M / M | C | `LANGSMITH_*` variables send content while the app logs "tracing disabled" | `main.py:35-45` | Use the SDK's own enabled check; disclose | Log matches traffic | A-12 |
| F-23 | M / L | CC | Unlocked first Chroma initialisation crashes simultaneous first runs | `rag/retriever.py:39-49` | Lock or create at startup | Two cold-start runs succeed | C-11, E-05 |
| F-24 | M / M | C | Only loop bound is `recursion_limit=50`; exceeding it discards everything | `research_graph.py:520` | Per-agent caps, then force an answer | `test_looping_researcher_still_produces_report` | B-09, D-23, E-09 |
| F-25 | M / L | C | Message history never trimmed | `research_graph.py:229, 360` | Trim tool output; token budget | Prompt size bounded | B-15 |
| F-26 | M / M | CC | Malformed tool call skipped silently and resent unanswered | `research_graph.py:408-421` | Answer it with an error message | Request history is well formed | B-14 |
| F-27 | M / M | C | Report "complete" when every source failed; invented references pass | `research_graph.py:273-391` | Require sources or label unsourced | All-fail run shows warning | B-11 |
| F-28 | M / M | C | Stop freezes the UI; reload or close loses the paid run; no cancel | `main.py:824-931` | Job registry, persist from worker, cancel | Reload mid-run keeps result | D-05, D-06, E-07 |
| F-29 | M / M | C | Any click during a chat edit discards it | `main.py:1032-1067` | Run in worker; disable controls | Click Download mid-edit | D-04 |
| F-31 | M / L | C | "Delete all chats" has no confirmation and leaves vectors and output files | `main.py:692-696` | Confirm; delete related data | Delete removes all content | D-08, A-15 |
| F-32 | M / M | U | Activity log does not scroll to the newest line | `main.py:891-894` | Autoscroll or newest first | Long run shows latest step | D-11 |
| F-37 | M / M | C | `.streamlit/` is git-ignored: fresh clone is unreadable in dark mode | `.gitignore` | Commit `config.toml`; ignore `secrets.toml` | Clone in dark mode is readable | E-15 |
| F-38 | M / L | CC | Bad config crashes at import or fails after paid calls; health stays ok | `config/settings.py:23-26` | Validate at startup | Bad values give clear message | E-11, B-19, C-14 |
| F-42 | M / M | C | No tests or CI | repository | Adopt `audit/tests`; add CI | CI runs on each change | E-20 |

### Low

| ID | Sev | V | Finding | Fix | Validation test | Sources |
|---|---|---|---|---|---|---|
| F-30 | L | C | First click on "Save my edits" ignored (`main.py:1004-1012`) | Use a form | One click saves | D-09 |
| F-33 | L | U | Sidebar covers the page on phones (`main.py:598`) | `initial_sidebar_state="auto"` | 390 px load | D-14 |
| F-34 | L | C | CLI says report was saved when it was not (`main.py:144`) | Save in code, print real path | Path exists | B-18, D-15, E-17, C-18 |
| F-35 | L | C | `[...]` in topic or error crashes or mangles CLI output | `rich.markup.escape` | `"a[/]"` runs | D-16 |
| F-36 | L | U | CLI tracebacks and loose argument parsing | `parse_args`, exit codes | EOF and Ctrl-C exit cleanly | A-14, D-17, D-18 |
| F-39 | L | U | Redaction edge cases; logs hard to diagnose | Extend patterns; log module and line | `test_redact_masks_quoted_key_name` | A-13, E-12 |
| F-40 | L | U | No lockfile; wrong minimum versions; unused and undeclared packages | Lock and correct | Clean install from lock | A-17, E-19, D-22 |
| F-41 | L | U | Advisories in chromadb, fastmcp, orjson, pillow; reachability not shown | Upgrade where fixed | `pip-audit` | A-18 |
| F-43 | L | C | README claims MCP and SSE connections the code does not make; missing LICENSE; `.env.example` deletion uncommitted | Correct docs; restore file | Follow README on a fresh clone | C-13, E-16, E-22 |
| F-44 | L | C | arXiv and Wikipedia queried over plain HTTP | Use HTTPS | Captured URL is https | A-16 |
| F-45 | L | C | Links with parentheses cut; links after the fifth dropped silently | Fix regex; tell the user | `test_extract_urls_keeps_balanced_parentheses` | B-17, D-19 |
| F-46 | L | C | Supervisor LLM call has no effect on routing | Remove or use | One fewer call per run | B-16 |
| F-47 | L | U | Minor MCP, citation, tool naming, output file, Chroma corruption, accessibility and hygiene items | See sources | Per source | C-15 to C-19, D-20 to D-22, D-24, E-18, E-21, E-22, A-19 |

## Assumptions

No requirements exist for users, traffic, availability or compliance. Severity is therefore given for two deployments. Load profiles (1 to 16 concurrent runs, 100 sequential, 20k chunks) are assumptions.
