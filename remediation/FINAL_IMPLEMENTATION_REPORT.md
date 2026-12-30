# Final Implementation Report (2026-12-30)

40 of the 41 items were implemented and passed independent QA against a fake model and loopback services. #35 (CI) is deferred; a test suite was still added. #2 is a mitigation: provider quota cannot be fixed in code.

Nothing is committed or pushed; all changes are in the working tree of branch `remediation`.

Proposal verdict: A = audit proposal approved, M = approved with modifications (reasons in `SOLUTION_REVIEW.md`, original proposals in `../audit/FINAL_AUDIT_REPORT.md`). Severity is shared-deployment / local. QA details and before/after evidence are in `qa/`.

## #1 No access control, open bind

- Severity: Critical / Medium. Proposal: M.
- Final solution: Binds 127.0.0.1; optional APP_PASSWORD with constant-time check and per-address throttling.
- Files: main.py, app/auth.py, .streamlit/config.toml
- Verification: test_password, test_password_gate, test_server_defaults_are_safe
- QA: PASSED (fake model)
- Remaining concern: One shared password; all holders see all chats

## #2 Rate limit / quota failures

- Severity: High / High. Proposal: M.
- Final solution: 1 call + 3 retries in one layer, Retry-After honoured, plain quota message.
- Files: config/llm.py, config/runtime.py, config/errors.py
- Verification: test_retry_policy, test_provider_errors_are_short_and_bounded
- QA: PASSED (fake model)
- Remaining concern: Code cannot add quota

## #3 Tool error aborts run; tool loops

- Severity: High / High. Proposal: A.
- Final solution: Errors returned to model; round caps; each tool at most 5 calls and 3 in a row; repeated call returns the earlier result (a failed one may run once more); failing tool disabled.
- Files: agents/tool_loop.py, agents/research_graph.py
- Verification: test_looping_researcher_still_produces_report, test_bad_tool_calls_are_answered
- QA: PASSED (fake model)
- Remaining concern: none identified

## #4 Unsafe save filename

- Severity: High / High. Proposal: A.
- Final solution: Slug, confined to output/, never overwrites.
- Files: tools/custom_tools.py
- Verification: test_report_files_stay_inside_output, test_report_files_are_never_overwritten
- QA: PASSED (fake model)
- Remaining concern: none identified

## #5 Report replaced, empty or truncated

- Severity: High / High. Proposal: A.
- Final solution: Application saves the report; output validated, one retry; model has no save tool.
- Files: agents/research_graph.py, tools/__init__.py
- Verification: test_chatter_is_not_taken_as_the_report, test_empty_answers_are_an_error, test_model_has_no_file_tool
- QA: PASSED (fake model)
- Remaining concern: A report under 30 characters counts as unusable

## #6 Anthropic temperature

- Severity: High / High. Proposal: A.
- Final solution: No temperature sent to Anthropic.
- Files: config/llm.py
- Verification: test_anthropic_request_has_no_temperature
- QA: PASSED (fake model)
- Remaining concern: Fake API only

## #7 arXiv returns unrelated papers

- Severity: High / High. Proposal: M.
- Final solution: AND terms, stop words dropped, narrower fallbacks, relevance sort, HTTPS.
- Files: mcp_server/research_mcp_server.py
- Verification: test_arxiv_requires_all_terms_over_https
- QA: PASSED (fake model)
- Remaining concern: Two live queries checked

## #8 API key cached across users

- Severity: High / Low. Proposal: A.
- Final solution: Embedding client is per run, not cached.
- Files: rag/retriever.py
- Verification: test_ui_key_wins_over_env, test_runs_do_not_share_the_knowledge_base
- QA: PASSED (fake model)
- Remaining concern: none identified

## #9 Progress events cross sessions

- Severity: High / Low. Proposal: A.
- Final solution: Per-run context for events.
- Files: config/runtime.py, agents/research_graph.py
- Verification: test_concurrent_runs_get_only_their_own_events
- QA: PASSED (fake model)
- Remaining concern: none identified

## #10 Research data shared across runs

- Severity: High / Medium. Proposal: M.
- Final solution: In-memory Chroma collection per run.
- Files: rag/retriever.py
- Verification: test_runs_do_not_share_the_knowledge_base
- QA: PASSED (fake model)
- Remaining concern: Knowledge base no longer persists

## #11 Tabs overwrite chat history

- Severity: High / Medium. Proposal: A.
- Final solution: SQLite with version checks; old JSON imported.
- Files: storage/history.py, main.py
- Verification: test_stale_writer_cannot_overwrite_or_resurrect, test_change_from_another_tab_is_shown_not_overwritten
- QA: PASSED (fake model)
- Remaining concern: A second concurrent edit is refused, not merged

## #12 SSRF

- Severity: High / Medium. Proposal: M.
- Final solution: Only public addresses, checked on each hop and on the connected address.
- Files: tools/safe_http.py
- Verification: test_scraper_refuses_unsafe_addresses, test_redirect_to_private_address_is_refused
- QA: PASSED (fake model)
- Remaining concern: HTTP proxies are ignored by the scraper

## #13 Prompt injection surface

- Severity: High / Medium. Proposal: M.
- Final solution: Outside text tagged untrusted; hidden text removed; fewer tools.
- Files: agents/sources.py, tools/page_text.py
- Verification: test_hidden_text_is_dropped, test_model_has_no_file_tool
- QA: PASSED (fake model)
- Remaining concern: Mitigation only: class-based hiding, CSS escapes and persuasive visible text pass

## #14 No timeouts or deadline

- Severity: Medium / Medium. Proposal: M.
- Final solution: Per-call timers, run deadline, cancel; parse time budget.
- Files: config/runtime.py, config/settings.py, tools/
- Verification: test_hanging_call_times_out_and_cancel_is_prompt
- QA: PASSED (fake model)
- Remaining concern: Abandoned threads end only at their network timeout

## #15 Stacked retries, raw errors

- Severity: Medium / Medium. Proposal: A.
- Final solution: Single retry layer for transient errors; safe messages.
- Files: config/llm.py, config/errors.py
- Verification: test_retry_policy, test_safe_error_hides_the_message_above_debug
- QA: PASSED (fake model)
- Remaining concern: none identified

## #16 Loop limit discards work

- Severity: Medium / Medium. Proposal: A.
- Final solution: Caps keep gathered work and force an answer.
- Files: agents/research_graph.py
- Verification: test_looping_researcher_still_produces_report
- QA: PASSED (fake model)
- Remaining concern: none identified

## #17 History never trimmed

- Severity: Medium / Low. Proposal: M.
- Final solution: Tool results and arguments capped; reporter gets passages and source list.
- Files: agents/tool_loop.py, agents/research_graph.py
- Verification: QA measurement (no dedicated test named)
- QA: PASSED (fake model)
- Remaining concern: none identified

## #18 Malformed tool call skipped

- Severity: Medium / Medium. Proposal: A.
- Final solution: Every call, including broken ones, gets an error answer.
- Files: agents/tool_loop.py, config/llm.py
- Verification: test_bad_tool_calls_are_answered
- QA: PASSED (fake model)
- Remaining concern: Overrides a private LangChain method

## #19 Success with no sources

- Severity: Medium / Medium. Proposal: A.
- Final solution: Warning in report and UI.
- Files: agents/research_graph.py
- Verification: test_run_without_sources_delivers_report_with_warning
- QA: PASSED (fake model)
- Remaining concern: none identified

## #20 List content breaks UI

- Severity: Medium / Medium. Proposal: A.
- Final solution: Content converted to text everywhere.
- Files: config/llm.py, agents/, main.py
- Verification: test_as_text_keeps_only_text_blocks, test_block_content_becomes_text
- QA: PASSED (fake model)
- Remaining concern: none identified

## #21 Truncated edit accepted

- Severity: Medium / Medium. Proposal: A.
- Final solution: Closing tag and normal finish required.
- Files: agents/report_editor.py
- Verification: test_editor_rejects_unusable_output
- QA: PASSED (fake model)
- Remaining concern: none identified

## #22 Junk and duplicates indexed, no URL

- Severity: Medium / Medium. Proposal: A.
- Final solution: Only successful sources indexed, deduplicated, with URL.
- Files: agents/sources.py, rag/retriever.py
- Verification: test_sources_are_indexed_retrieved_and_cited, test_failure_detection
- QA: PASSED (fake model)
- Remaining concern: none identified

## #23 Fragile history file

- Severity: Medium / Low. Proposal: A.
- Final solution: Corrupt data preserved aside; storage errors shown.
- Files: storage/history.py
- Verification: test_corrupt_json_is_preserved, test_corrupt_database_is_moved_aside, test_unusable_storage_is_an_error
- QA: PASSED (fake model)
- Remaining concern: none identified

## #24 Concurrent start race

- Severity: Medium / Low. Proposal: A.
- Final solution: Isolated per-run state plus initialisation lock.
- Files: rag/retriever.py
- Verification: test_concurrent_runs_get_only_their_own_events; QA stress
- QA: PASSED (fake model)
- Remaining concern: none identified

## #25 Stop or refresh loses run

- Severity: Medium / Medium. Proposal: M.
- Final solution: Background jobs, re-attach by URL, Cancel.
- Files: app/jobs.py, main.py
- Verification: test_research_job_saves_its_own_result, test_running_job_locks_the_page_and_can_be_cancelled
- QA: PASSED (fake model)
- Remaining concern: Jobs do not survive a server restart

## #26 Click discards edit

- Severity: Medium / Medium. Proposal: M.
- Final solution: Edits run as background jobs; controls disabled.
- Files: app/jobs.py, main.py
- Verification: test_edit_job_keeps_version_and_records_links
- QA: PASSED (fake model)
- Remaining concern: none identified

## #27 Delete without confirm, data stays

- Severity: Medium / Low. Proposal: M.
- Final solution: Confirm; deletes chats, recorded files, legacy history.json and backups.
- Files: storage/history.py, main.py
- Verification: test_delete_all_removes_recorded_files_only
- QA: PASSED (fake model)
- Remaining concern: Old files in output/ remain

## #28 Log does not follow progress

- Severity: Medium / Medium. Proposal: A.
- Final solution: Newest step stays visible.
- Files: app/render.py, main.py
- Verification: test_plain_and_log_html; browser QA
- QA: PASSED (fake model)
- Remaining concern: none identified

## #29 Unbounded download

- Severity: Medium / Low. Proposal: A.
- Final solution: 2 MB cap, total deadline, text types only, bounded parser.
- Files: tools/safe_http.py, tools/page_text.py
- Verification: test_download_is_capped_even_when_compressed, test_unreadable_pages
- QA: PASSED (fake model)
- Remaining concern: Worst 2 MB page takes about 5 s to parse

## #30 Remote images auto-load

- Severity: Medium / Medium. Proposal: A.
- Final solution: Images rendered as links.
- Files: app/render.py
- Verification: test_images_become_links; browser QA
- QA: PASSED (fake model)
- Remaining concern: none identified

## #31 Devcontainer disables protections

- Severity: Medium / Medium. Proposal: A.
- Final solution: CORS/XSRF disabling flags removed.
- Files: .devcontainer/devcontainer.json
- Verification: Review
- QA: PASSED (fake model)
- Remaining concern: Container not launched

## #32 Tracing on while logged off

- Severity: Medium / Medium. Proposal: A.
- Final solution: True tracing status and notice.
- Files: main.py
- Verification: QA variable matrix
- QA: PASSED (fake model)
- Remaining concern: No live LangSmith check

## #33 Theme file git-ignored

- Severity: Medium / Medium. Proposal: A.
- Final solution: config.toml un-ignored; secrets.toml ignored.
- Files: .gitignore
- Verification: git check-ignore
- QA: PASSED (fake model)
- Remaining concern: config.toml still has to be committed

## #34 No config validation

- Severity: Medium / Low. Proposal: A.
- Final solution: Bad values warn and fall back, or fail clearly.
- Files: config/settings.py
- Verification: test_bad_number_falls_back_to_default, test_unknown_provider_is_rejected
- QA: PASSED (fake model)
- Remaining concern: none identified

## #36 Save button; mobile sidebar

- Severity: Low / Low. Proposal: A.
- Final solution: Form for manual save; sidebar auto.
- Files: main.py
- Verification: Browser QA (390 and 320 px)
- QA: PASSED (fake model)
- Remaining concern: No real phone

## #37 CLI messages, markup, arguments

- Severity: Low / Low. Proposal: A.
- Final solution: Real path, escaped markup, exit codes.
- Files: main.py
- Verification: test_cli_* (7 tests)
- QA: PASSED (fake model)
- Remaining concern: Non-UTF-8 argument still gives a traceback

## #38 Link parsing

- Severity: Low / Low. Proposal: A.
- Final solution: Balanced parentheses; skipped links reported.
- Files: agents/report_editor.py
- Verification: test_links_keep_balanced_parentheses, test_editor_reports_failed_and_skipped_links
- QA: PASSED (fake model)
- Remaining concern: none identified

## #39 Dependencies

- Severity: Low / Low. Proposal: M.
- Final solution: Direct dependencies corrected; requirements.lock.
- Files: requirements.txt, requirements.lock
- Verification: Fresh install, pip-audit
- QA: PASSED (fake model)
- Remaining concern: Advisories remain in chromadb, orjson, pillow

## #40 Redaction; plain HTTP

- Severity: Low / Low. Proposal: A.
- Final solution: Broader redaction; HTTPS.
- Files: config/logging_setup.py, mcp_server/
- Verification: test_redact_masks_keys, test_registered_secret_and_paths_are_redacted
- QA: PASSED (fake model)
- Remaining concern: none identified

## #41 Docs, dead supervisor call, minor

- Severity: Low / Low. Proposal: M.
- Final solution: README matches code; supervisor and unused code removed.
- Files: README.md, agents/, mcp_server/
- Verification: Review
- QA: PASSED (fake model)
- Remaining concern: README says MIT but there is no LICENSE; .env.example still deleted

## #35 No tests or CI

- Severity: Medium / Medium. Deferred: CI was not requested. `tests/` (129 tests) was added; no CI pipeline exists.
