# Specialist D: functional QA, frontend, end user, accessibility

Scope: `main.py` UI and CLI, driven through the real interface (Streamlit 1.69.0, Playwright Chromium headless, fake loopback LLM). No paid calls, nothing written to the real project.

## How to re-run

```
S=/tmp/claude-1000/s/196745769850/scratchpad; D=$S/agents/D; source $S/harness/env.sh
cd $D/app
$VENV/bin/python $D/scripts/fake_plus.py &            # fake LLM + 2 test pages on :8761
APP_DIR=$D/app FAKE_LLM_URL=http://127.0.0.1:8761/v1 $VENV/bin/streamlit run $HARNESS/run_app.py \
  --server.headless true --server.address 127.0.0.1 --server.port 8611 &
cd $D/scripts && $VENV/bin/python s03_edit_history.py   # any sNN_*.py; CLI: s20_cli.sh, s21_ctrlc.py
```
Screenshots: `$D/shots/`. Playwright Chromium was installed with `playwright install chromium`.

Severity is (local = one trusted user on localhost) / (shared = others can reach the UI). One value means both.

## Summary

| ID | Sev local/shared | Title | Status |
|----|------|-------|--------|
| D-01 | Medium/High | Progress events of concurrent runs go to the wrong browser session | Confirmed |
| D-02 | High | Each tab saves its own stale chat list: finished reports lost, deleted chats come back | Confirmed |
| D-03 | High | Truncated model output accepted as a successful edit and replaces the report | Confirmed |
| D-04 | Medium | Clicking anything during a chat edit silently discards the edit | Confirmed |
| D-05 | Medium | Streamlit "Stop" leaves the UI frozen on "Researching" | Confirmed |
| D-06 | Medium | Refresh/close during research loses the paid result; no cancel, no warning | Confirmed |
| D-07 | Medium | Empty model answer: no report, no error, phantom chat that vanishes on reload | Confirmed |
| D-08 | Medium | "Delete all chats" is one click, no confirmation, no undo | Confirmed |
| D-09 | Medium | First click on "Save my edits" after typing does nothing | Confirmed |
| D-10 | Medium | Corrupt history file is silently overwritten; save failures and 50-chat eviction are silent | Confirmed |
| D-11 | Medium | Live activity log stays scrolled to the top; current step is hidden | Confirmed |
| D-12 | Medium | Errors: raw text, 25-32 s of invisible retries (incl. bad key), no retry, topic lost | Confirmed |
| D-13 | Medium | Report replaced by "The report has been saved." when the model saves then confirms | Confirmed (depends on model behaviour) |
| D-14 | Medium | On phones the sidebar covers the page on load and stays open after picking a chat | Confirmed |
| D-15 | Medium | CLI says "Report also saved to ./output/" when nothing was saved | Confirmed |
| D-16 | Medium | CLI crashes or mangles topic/error text containing `[...]` | Confirmed |
| D-17 | Low | CLI argument handling: flags swallowed or sent as topic, blank topic runs paid research | Confirmed |
| D-18 | Low | CLI prints tracebacks for EOF, Ctrl-C, missing key, bad provider, API errors | Confirmed |
| D-19 | Low | Links with parentheses are cut; links after the 5th are dropped without notice | Confirmed |
| D-20 | Low | Unsaved manual-editor draft discarded without warning | Confirmed |
| D-21 | Low | Text contrast below WCAG AA; progress not announced to screen readers | Confirmed |
| D-22 | Low | Much of the custom CSS no longer matches the installed Streamlit | Confirmed |
| D-23 | Low | Runaway tool loop shows a raw LangGraph recursion error and loses all work | Confirmed |
| D-24 | Info | Small input and state issues | Confirmed |

---

## D-01 Progress events of concurrent runs go to the wrong session
Category: concurrency / privacy. Severity: Medium / High. Confirmed.
Location: `agents/research_graph.py:42-51, 506-524` (module global `_status_callback`).
Expected: each session sees only its own run's activity.
Actual: the second run replaces the callback. Tab B receives tab A's model "thinking" and the rest of A's events; tab A's log stops after two lines. When the first run ends it sets the global to `None`, silencing the other run too.
Repro: `s07_two_tabs.py` part A (A starts, 1.5 s later B starts).
Evidence (tab B's log; "thought-for-first-call" is the answer to A's request):
```
Starting research pipeline for: topic-B
Supervisor assessing phase: research
thought-for-first-call
Supervisor decided next action for phase: research
... RAG Builder complete / Reporter finished
```
Tab A's log: only "Starting research pipeline for: PRIVATE-A salary review / Supervisor assessing phase". Screenshots 13_tabA, 13_tabB.
Impact: on a shared instance one user sees another's model output and tool arguments (which include search queries), and it is saved into their chat history. Progress display is wrong for both.
Fix: pass the callback per run (ContextVar, as `config/llm.py` does, or graph config). Validate: two interleaved runs, assert each log contains only its own topic and markers.

## D-02 Stale per-tab chat list overwrites saved chats
Category: data integrity. Severity: High / High. Confirmed.
Location: `main.py:621-622` (list loaded once per session), `544-551`, `915-926`, `943-952`, `692-695`.
Expected: all finished research is kept; deleted chats stay deleted.
Actual: each save writes the session's whole in-memory list, so the last writer wins.
Repro: `s07_two_tabs.py` parts A-C.
Evidence:
```
A research + B research concurrently -> history topics: ['topic-B']      (A's report gone; A's sidebar after reload has only topic-B)
after A: ['made in tab A']
after B: ['made in tab B']
after A delete all: []
after B edit: ['Seed topic']                                             (deleted chat is back)
```
Impact: paid reports are lost with no message; "Delete all" is not reliable for removing sensitive content.
Fix: under a file lock, re-read and merge by a stable chat id (not list index) on every write; or use SQLite. Validate: the three sequences above keep A and B, and deletions stay deleted.

## D-03 Truncated edit output replaces the report as "success"
Category: data integrity. Severity: High. Confirmed.
Location: `agents/report_editor.py:77` (regex accepts `$` in place of `</report>`); `finish_reason` is never checked.
Expected: output cut off at the token limit is rejected and the old report kept.
Actual: the partial text becomes the report; the chat shows the model's success summary.
Repro: `s04_chat_edits.py` case 5 (fake returns `<report>` without `</report>`, `finish_reason=length`).
Evidence: reply `Shortened the summary.`; report went from 105 chars to `'# Seed report\n\n## Summary\nseed sum'`. Screenshot 08_truncated.
Impact: the editor asks for the full report back with `max_tokens=8192`, so long reports can hit this. The loss is easy to miss (only the tail disappears). Recoverable by Undo only while noticed within 20 versions. How often real models truncate here: not tested.
Fix: require `</report>` and reject `finish_reason in {length, max_tokens}`. Validate: the same fake response must leave the report unchanged and show an error.

## D-04 Any click during a chat edit silently discards it
Category: UX / reliability. Severity: Medium. Confirmed.
Location: `main.py:1032-1067` (`pending_edit` cleared before the call; synchronous call in the script thread; only the chat box is disabled).
Expected: the edit completes, or controls are disabled and the user is told.
Actual: clicking "Download report" or another saved chat while "Updating the report…" reruns the script. The LLM call is made (and billed), but the report is unchanged, the instruction disappears from the thread, and nothing is saved. Download, Delete all and saved chats were all enabled.
Repro: `s05_interrupt_edit.py`.
Evidence:
```
== download_click     LLM calls: 1 | history saved edit: False | history chat msgs: 0 | thread: []
== open_other_chat    LLM calls: 1 | history saved edit: False | history chat msgs: 0 | thread: []
== expand_manual / press_r_key: edit survived
```
Fix: run edits like research (worker thread, `running` flag disabling controls) and keep `pending_edit` until the result is stored. Validate: rerun the script; the edit must land or the buttons must be disabled.

## D-05 "Stop" freezes the UI
Category: reliability. Severity: Medium. Confirmed.
Location: `main.py:819, 824-899` (`running` is only reset after the polling loop finishes). Streamlit's Stop button is visible during runs.
Actual: after Stop the page shows "Researching: …" forever; chat box, New chat, saved chats and provider stay disabled. The worker still finishes and bills, and the result is dropped. Recovery: reload (loses it) or a rerun (`r` key), which starts the whole research again.
Repro: `s06_run_interrupts.py` part C.
Evidence: `25 s after Stop: still 'Researching': True | input disabled: True | LLM calls: 3 | history: 0`; after one rerun: 3 new LLM calls, `history: 1`. Screenshot 12_after_stop.
Fix: keep the job (thread, queue, result) in `session_state` or a job registry and re-attach on rerun instead of restarting; reset `running` in `finally`; offer a real Cancel. Validate: Stop then any interaction starts no new run and controls come back.

## D-06 Refresh or closing the tab loses the research
Category: reliability / missing feature. Severity: Medium. Confirmed.
Location: `main.py:838-926` (result is saved only by the script run that started it).
Repro: `s06_run_interrupts.py` part A. Evidence: `LLM calls after waiting: 3 | history entries: 0 | sidebar has topic: 0`.
Also: there is no Cancel button and no "don't refresh" notice. The CLI writes nothing either if interrupted.
Fix: persist from the worker thread (or a job store), not from the UI script. Validate: reload mid-run, the report appears in Chats.

## D-07 Empty model answer gives a silent blank result
Category: error handling. Severity: Medium. Confirmed.
Location: `main.py:907-926` (saved even when empty), `534-541` (filtered out on load), `959` (nothing rendered). CLI: `main.py:131-144`.
Actual: the UI returns to the suggestions page with no error; the sidebar gets a chat that opens to nothing and disappears after reload. CLI prints an empty report section, says it was saved, exit code 0.
Repro: fake script `[{},{},{"content":""}]`; `s19_reload.py`, `s08_errors.py`, `s20_cli.sh` "empty report".
Evidence: `history: [('empty answer topic', '')]`; `listed before reload: 1 / listed after reload: 0`. Screenshot 16_empty_report.
Fix: treat a blank report as a failure (error + keep topic; CLI non-zero exit). Validate: same script shows an error.

## D-08 "Delete all chats" has no confirmation
Category: UX, irreversible action. Severity: Medium (higher when shared: the list is global). Confirmed.
Location: `main.py:692-696`. One click: `after Delete all: history file: []` (`s03`). It sits directly under the saved-chat buttons, full width. There is no per-chat delete, so this is also the only way to remove one chat.
Fix: confirm dialog, per-chat delete, or soft delete. Validate: one click must not destroy data.

## D-09 "Save my edits" ignores the first click
Category: frontend bug. Severity: Medium. Confirmed.
Location: `main.py:1004-1012` (`disabled` depends on the text area value, which Streamlit only receives on blur).
Actual: after typing, the button still looks disabled; the first click only blurs the box and enables it. The second click saves. 3 of 3 attempts.
Repro: `s11_save_click.py`. Evidence: `attempt N click 1: saved=False / click 2: saved=True`. Screenshot 04_manual_typed_before_blur.
Impact: a user can click once, believe it saved, move on, and lose the draft (D-20).
Fix: wrap the editor in `st.form`, or leave the button enabled and check inside the handler. Validate: one click saves.

## D-10 Persistence failures are silent and destructive
Category: data integrity. Severity: Medium. Confirmed.
Location: `main.py:536-541, 550-551, 924`.
Repro: `s16_persistence.py`.
- Truncated `history.json` with 5 chats: UI shows "No saved chats yet", no warning; after one research the file holds only the new chat and there is no backup.
- Read-only `sessions/`: chat listed in the sidebar, `file exists: False`, no warning; it is gone on restart.
- 51st chat: the oldest is deleted, no warning (`count: 50 first: chat-01`).
Fix: rename a corrupt file aside and warn; surface save errors; say when the cap evicts. Validate: corrupt file is preserved and a warning is shown.

## D-11 Activity log does not follow progress
Category: frontend / progress display. Severity: Medium. Confirmed.
Location: `main.py:891-894`, CSS `327-338` (360 px scroll box, re-rendered each event), `508-523`.
Actual: with 35 lines, `{scrollTop: 0, scrollHeight: 1468, clientHeight: 360}`: the user sees the oldest lines while the newest are below the fold. Agent "thinking" text is also rendered as Markdown, so headings in it become very large and push everything else away (screenshot 33_long_log, 13_tabB).
Repro: `s17_progress.py` part 1.
Fix: newest-first or auto-scroll (`st.container(height=…)` with chat-style autoscroll); escape Markdown in log lines. Validate: the latest line is visible during a long run.

## D-12 Error states
Category: error handling / UX. Severity: Medium. Confirmed.
Location: `config/settings.py:35-50` (retries every exception 5 times, on top of the client's own retries), `main.py:856-857, 903-904, 939-940, 1058-1060`.
Evidence (`s08_errors.py`):
```
401 bad key      24.7 s, 5 requests   "Error code: 401 - Incorrect API key provided"
404 bad model    24.8 s, 5 requests
429 rate limit   31.8 s, 15 requests
edit with 500    31.2 s, 15 requests
429 mid-run, UI after 18 s shows only: "Starting research… | Supervisor assessing phase"  (12 requests already sent)
```
(The times include about 2 s of page-settle wait.) Raw provider text is shown with no advice; there is no Retry button; the topic (and a failed edit instruction) must be retyped; a failure at the report stage throws away all gathered research. With no API key, the typed topic disappears from the page.
Fix: do not retry 4xx except 408/429; emit "retrying" events; map common errors to plain advice; keep the topic and add Retry. Validate: a 401 fails in under 3 s with one request.

## D-13 Report can be replaced by the save confirmation
Category: functional correctness. Severity: Medium. Confirmed mechanism; real-model frequency not tested.
Location: `agents/research_graph.py:390` (report = content of the last reporter message only).
Repro: fake script: reporter calls `save_report(content="# FULL REPORT body")`, then answers "The report has been saved."
Evidence: CLI "Research Report" section shows `The report has been saved.`; the full text is only in `output/t_*.md`, which the UI never links.
Fix: fall back to the `save_report` content, or save the report in code and remove that tool from the model. Validate: the same script displays the full report.

## D-14 Mobile layout
Category: responsive. Severity: Medium. Confirmed (390 px and 320 px, Chromium emulation).
Location: `main.py:598` (`initial_sidebar_state="expanded"`).
Actual: on load the 300/288 px sidebar overlays the page and the chat box is covered; after tapping a saved chat the sidebar stays open over the report. First-time phone users see settings, not the app.
Repro: `s12_mobile.py`. Evidence: `sidebar (x,width) on load=(0, 300) | chat input covered: True`; same after picking a chat. Screenshot 23_iphone_first_load.
Fix: use `"auto"`. After collapsing, the layout is usable (25_iphone_report, 29_320_combined); minor: "1 min" wraps in stat tiles and stepper connectors shrink to dots at 320 px.

## D-15 CLI claims a file was saved
Severity: Medium. Confirmed. Location: `main.py:144`.
Evidence: run prints `Report also saved to ./output/ directory`; `output/ files: 0`. The file exists only if the model chose to call `save_report`.
Fix: write the file in code and print its real path. Validate: path printed exists and matches the report.

## D-16 Rich markup in CLI text
Severity: Medium / Medium. Confirmed. Location: `main.py:93, 124`.
- `python main.py "arrays a[/]"` -> `rich.errors.MarkupError` traceback, exit 1, no research.
- `"list[int] and [bold] generics"` is echoed as `list and  generics`.
- A provider error containing `[/v1/x]` raises `MarkupError` inside the error handler, hiding the real error.
Fix: `rich.markup.escape()` on every interpolated value. Validate: the three cases print literally.

## D-17 CLI argument handling
Severity: Low. Confirmed (`s20_cli.sh`). Location: `main.py:82-89, 1077`.
| Command | Result |
|---|---|
| `"my topic" --verbose` | topic sent: `my topic --verbose` |
| `-v "my topic"` | topic sent: `-v my topic` |
| `--verbose "my topic"` / `--topc "my topic"` | topic ignored, interactive prompt, no "unknown option" |
| `"   "` | accepted; 3 LLM calls for a blank topic |
| `--help` | positional topic form not documented |
Positional, unquoted words, `--topic`, `-t`, empty line at prompt (clean message, exit 1) work.
Fix: `parser.add_argument("topic", nargs="*")`, `parse_args()`, strip then reject blank.

## D-18 CLI tracebacks
Severity: Low. Confirmed (`s20_cli.sh`, `s21_ctrlc.py`). Location: `main.py:89, 121-125`.
EOF at prompt: `EOFError` traceback. Ctrl-C at prompt / mid-run: `KeyboardInterrupt` traceback (4 / 51 frames), exit -2 within 0.4 s. Missing key, bad `LLM_PROVIDER`, 401: friendly line followed by a full traceback (36 frames for 401, after 27 s). The CLI also prints INFO log lines to stderr over the run and shows no pipeline progress, only a spinner.
Fix: catch `EOFError`/`KeyboardInterrupt` (exit 1/130); `sys.exit(1)` instead of `raise`.

## D-19 Link extraction
Severity: Low. Confirmed (`s04_chat_edits.py` cases 2-3). Location: `agents/report_editor.py:34, 64`.
`…/wiki/Foo_(bar)` is fetched as `…/wiki/Foo_(bar` and fails (common for Wikipedia). Seven links: five processed, links 6 and 7 never mentioned.
Fix: balanced-parenthesis handling; tell the user which links were skipped.

## D-20 Manual draft discarded silently
Severity: Low. Confirmed (`s10_manual_render.py`). Location: `main.py:1004-1009`.
Unsaved text is gone after opening another chat and returning, or after a chat edit; no warning. Clearing the editor disables Save with no explanation.

## D-21 Accessibility
Severity: Low. Confirmed (`s14_a11y.py`, computed-style contrast; approximate over gradients).
Below 4.5:1 for small text: section labels "Try one of these"/"Edit this report" 2.47; sidebar subtitle 2.83; chat help box 2.89; pipeline descriptions and stat labels (Words, Read time, Research time) 3.19 (`--muted: #8A8FA8`, `main.py:158`); key caption 3.58.
`aria-live`/status regions on the page: 0 observed in idle state, and the progress log is plain HTML, so research progress is not announced. The selected saved chat is shown by colour/inset only (no `aria-current`).
OK: `lang=en`, title, all buttons named, chat box labelled, keyboard reaches and activates every main control, visible focus on buttons and inputs, `prefers-reduced-motion` honoured in CSS (code). No screen reader test was done.

## D-22 Stale CSS selectors
Severity: Low. Confirmed. Location: `main.py:258-292, 373-381, 413-422, 487`.
Under Streamlit 1.69.0: 0 nodes for `div[data-baseweb="input"|"base-input"|"select"]`, `stVerticalBlockBorderWrapper`, `stMain`, and the `.ara-suggest + stHorizontalBlock` selector. So suggestion cards render as faint chips, the report has no card background or heading styling, and the pill inputs do not apply. `requirements.txt` has only `streamlit>=1.25.0`, so the look changes between installs. Related, code-reading only: `width="stretch"` needs a much newer Streamlit than 1.25.
Fix: pin Streamlit and key styles on `st-key-*` classes.

## D-23 Recursion limit surfaces raw
Severity: Low. Confirmed (`s17_progress.py`). Location: `agents/research_graph.py:520`.
A model that keeps calling tools: 26 LLM calls, then `Recursion limit of 50 reached without hitting a stop condition. You can increase the limit by setting the recursion_limit config key…`; nothing is kept.
Fix: cap tool rounds per node and force a final answer.

## D-24 Small issues (Info, Confirmed)
- No topic length limit: a 200,000-character topic produced about 400 kB prompts per call and filled the page with the topic chip (21_huge).
- Switching provider and back clears the typed API key and custom model ID (`s23`).
- Topic, chip, sidebar label and chat instruction are interpreted as Markdown/LaTeX (`$x$ and $5 to $10` rendered as math). HTML is shown literally. Dollar amounts in report bodies rendered correctly.
- A second submit fired before the input disables replaces the first topic (seen once with scripted input).
- Saved-chat timestamps have no year; the label's line break collapses so date and topic run together.

---

## User-journey assessment

Confusing states
- The one chat box changes meaning: topic before a report exists, edit instruction after. A question ("What does this say about X?") gets "The model did not return an updated report" (confirmed, `s04` case 4). To start a new topic you must know to press New chat.
- After a refresh the page is empty even though the chat is in the sidebar.
- "Stop" looks like cancel but freezes the app (D-05).
- The README tells users to `cp .env.example .env`; that file is deleted in the audited tree.

Irreversible actions
- Delete all chats (D-08); 50-chat eviction and corrupt-file overwrite (D-10); unsaved manual draft (D-20); two tabs (D-02). Undo has no redo and keeps 20 versions.

Missing expected features
- Cancel a run; retry a failed run; delete/rename/search a single chat; confirmation dialogs; ask questions about a report without editing it; view what changed in an edit (diff) before accepting; link to the saved `output/` file; export formats other than `.md`; warning when a report is truncated or blank.

## Checked and fine
- Research -> save -> reopen -> manual edit -> undo -> download -> delete all happy path; downloaded bytes equal the stored report.
- Chat edit without links and with a good + a 404 link: page text reached the prompt, per-link status shown.
- Non-report answer to an edit keeps the old report with a clear message.
- Unicode/RTL/emoji topics and filenames; path characters in the topic are neutralised in the download name.
- Blank UI input cannot be submitted; double Enter and double-clicked suggestion start one run.
- Missing key and invalid `LLM_PROVIDER` messages in the UI are clear.
- A UI-typed key was used, was not in `history.json` or the server log; custom model ID was used.
- Undo history capped at 20. HTML in topic/instruction displayed as text.
- Real `streamlit run main.py` loads with no exceptions (page load only).

## Not tested / limits
- Real providers: model behaviour, latency, truncation frequency, cost. Anthropic path in the UI (would download a local embedding model).
- Firefox, Safari, real phones, screen readers, browser zoom, Windows terminals.
- Stop button during a chat edit. MCP server (out of scope). Security exploitation and load (other specialists).
- Test method note: tests ran through `harness/run_app.py`, which imports `main` once rather than re-executing it on each rerun; no behaviour above depends on that.
