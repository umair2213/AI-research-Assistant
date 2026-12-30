# QA 1: functional and regression (final)

**Result:** all 16 items in scope are QA PASSED against the fake LLM. No release-blocking defect found; a few low-severity ones are listed below.

## Method

- Copy of the app without `.env`; loopback fake LLM; Chromium via Playwright (desktop, 390 px, 320 px; two separate
  browser contexts); real CLI processes; baseline from `worktree-before-remediation.tar`.
- The scratch workspace was lost to a reboot part way. Browser and CLI results from before it are recorded from
  that session's captured output (no product file changed in between); everything else was run afterwards.
- The pre-change app needed a small `langchain_community` stand-in after the rebuild, only to create a legacy
  `history.json` and to reproduce #28.
- Not covered: live LLM, embeddings, Tavily, Brave, LangSmith (NOT VERIFIABLE), other browsers, real phones, Windows/macOS.

## Status

| # | Status | Before (baseline) | After (executed) |
|---|---|---|---|
| 1 | QA PASSED | audit reproduction (0.0.0.0, no gate) | `streamlit run main.py` listens on 127.0.0.1 only. Password gate: no chat input or chat list, wrong and empty refused (about 2 s delay), job link gated, second context gated. |
| 5 | QA PASSED | "I saved it." stored as the report | Chatter replaced by the retried report; empty answer shows an error and saves nothing; CLI saves the file itself. |
| 11 | QA PASSED | stale tab's edit removed the other tab's chat | Both chats and both tabs' edits kept; stale manual save refused with a warning; deleted chat stays deleted. |
| 20 | QA PASSED | `AttributeError: 'list' object has no attribute 'split'` | Block content renders as text. |
| 21 | QA PASSED | `_parse` accepted a report with no closing tag | Missing tag, empty report and `finish_reason=length` rejected; old report kept. |
| 23 | QA PASSED | corrupt JSON overwritten, old data gone | Bad JSON copied aside, damaged DB moved aside, notice recorded (tests); unwritable DB shows an error and the report stays on screen. Legacy JSON from the old app imported with report, chat, undo and log. |
| 25 | QA PASSED | run lost on refresh | Refresh mid-research and mid-edit re-attach, result saved once, no duplicate calls; closed tab still saves; no Stop button appears; Cancel returns control in 0.3 s and saves no chat or file. |
| 26 | QA PASSED | edit lost on Download click | Controls disabled during edit; edit lands despite the click. |
| 27 | QA PASSED | one click deleted all | Confirm and Keep work; delete removes rows, recorded report files and `history.json`; unrelated file in `output/` kept. |
| 28 | QA PASSED | 50 lines, newest not visible | Newest line visible in an overflowing log. |
| 33 | QA PASSED | `.streamlit/` ignored | `git check-ignore`: `config.toml` un-ignored, `secrets.toml` ignored. |
| 36 | QA PASSED | first Save click ignored; sidebar covered input at 390/320 px | One click saves; sidebar starts off screen at both widths. |
| 37 | QA PASSED | MarkupError on `a[/]`, EOFError traceback, false "saved" message | Markup shown literally; real path printed; `--bogus`, both forms, blank exit 2; EOF and Ctrl-C exit 130; no key, bad provider, 401, empty answer, unwritable output exit 1. |
| 38 | QA PASSED | closing parenthesis cut; links after 5 silent | Balanced parentheses kept; skipped links listed. |
| 39 | QA PASSED | no lock file | Fresh Python 3.11.11 venv from `requirements.lock`: 167 packages, `uv pip check` clean, suite passes, Streamlit UI works on it. All third-party imports are declared. `pip-audit` still reports advisories in chromadb 1.5.9, orjson 3.13.0, pillow 13.0.0, with no fix version listed. |
| 41 | QA PASSED (residuals below) | 3 LLM calls for a no-tool run | 2 calls (no supervisor); README claims checked against behaviour. |

## Journeys

Concurrent research in two contexts: no cross-talk in page, log or saved rows. Cancel then immediately a new run:
only the new one saved. Cancel after a refresh mid-edit: report unchanged. UI-typed key used for the run, absent from
a second context, not found on disk or in logs. Edit of a chat deleted elsewhere: "That chat was deleted.", no LLM call.
Edit of an unsaved (storage failed) report works. No browser page errors.

## New defects and observations

| Severity | Finding |
|---|---|
| Low (Medium if exposed to a network) | All sign-in attempts share one lock and each wrong one holds it 2 s (`app/auth.py:34-39`). With 15 wrong attempts queued, the correct password waited 29.8 s; the queue is unbounded, so anyone who can reach the page can keep the owner out. Repro: start 15 threads calling `auth.check("x")`, then time a correct call. |
| Low | Two tabs editing the same chat at once: the second result is discarded after the paid call, and the typed instruction is not kept in the chat. The message "changed in another tab, so nothing was saved" is shown (`app/jobs.py:239-246`). |
| Low | Manual save from a stale tab: the typed draft is discarded (the text box resets to the newer report); only the "changed in another tab" warning is shown (`main.py:987, 992`). |
| Low | "Delete all chats" in one tab does not stop a research run in another; that chat and file appear afterwards, and the confirm count does not include it. |
| Low | Chats imported from old `history.json` have no recorded files, so their old files in `output/` survive "Delete all" although the confirm text mentions report files (documented decision in SOLUTION_REVIEW). |
| Low | #41 leftovers: README says MIT but there is no `LICENSE`; `.env.example` is still deleted in the working tree; comments in `mcp_server/mcp_client.py` still describe an SSE connection. |
| Info | Ctrl-C while Python is still importing (first few seconds of the CLI) kills it with a traceback; during a run it exits cleanly. |
| Info | A report under 30 characters is treated as unusable and retried (`agents/research_graph.py`, `_looks_like_report`). |
| Info | Old JSON is imported only when the database is first created; a `history.json` copied in later is ignored. |

## Regression suite

`tests/` (`conftest.py`, `fake_llm.py`, `pytest.ini`, `test_config.py`, `test_pipeline.py`, `test_tools.py`,
`test_storage_jobs.py`, `test_ui_cli.py`): offline (non-loopback sockets refused), `.env` loading disabled, fake
credentials, all files under pytest temp directories.

- Run from a copy: **129 passed** on Python 3.11.11 (fresh lock venv) and 3.12.3.
- Line and branch coverage **85 %**. Lowest: `mcp_server/stdio_client_spike.py` 0 % (spike, not used by the app),
  `tools/__init__.py` 15 % (lazy imports), `mcp_server/research_mcp_server.py` 77 %, `tools/safe_http.py` 79 %.
- The UI is driven through Streamlit's `AppTest`; browser-only behaviour (scroll position, mobile layout, real
  reload) is not in the suite.
- Only `pytest` is required (README also names `pytest-timeout`, which is not used). Set `PYTHONDONTWRITEBYTECODE=1`
  to stop pytest writing `tests/__pycache__`.
- `audit/tests` was written for the old interfaces and was not edited; `tests/` replaces it.
