# Validator V: independent check of the A, B, C, D, E reports (2026-12-29)

Method: own scripts in `agents/V/t/` against my own role-based fake (`fake.py`, stateless per role, ports 8791-8794, so no shared reply queue between roles),
and the real `streamlit run main.py` (not `run_app.py`, which imports `main` once) with only the base URL changed in my copy.
Library behaviour checked in `$S/venv` source. Real arXiv queried with one generic query. No real LLM, no `.env`.
Note: one test instance started with the devcontainer flags listened on `*:8691` with fake keys for a few seconds; stopped.

Severity: **shared / local** (note: B and D wrote local/shared in their reports; A, C, E wrote shared/local).
Verdicts: **C** = Confirmed, **CC** = Confirmed with correction, **U** = Unverified (not re-run by me). Nothing failed to reproduce.

## Unique root causes

| ID | Title | Covers | Verdict | Sev shared/local | Evidence I observed / reason for change |
|---|---|---|---|---|---|
| F-01 | No authentication; binds all interfaces by default | A-01 | C | Critical / Medium | `ss` shows `*:8691` without `--server.address`; project `config.toml` sets no address; no gate in `main.py`. |
| F-02 | Embedding client (with first caller's API key) cached process-wide | A-07, C-01, E-01 | C | High / Low | Run B chat used key B, embeddings used key A; after "revoking" A, B fails `AuthenticationError`. Local: only a changed sidebar/.env key is affected until restart. Anthropic (local embeddings) not affected. |
| F-03 | Global progress callback | A-09, B-13, D-01, E-02 | CC | High / Low | Real UI: B's log held THOUGHT-OF-ALICE, A's stopped at 2 lines. Cross-delivery happens only while the later run is still running; if it finishes first, A's events are simply dropped (`None`). |
| F-04 | One never-cleared vector collection for all runs/users | A-08, B-12, C-03, E-10 (mixing) | CC | High / Medium | Second user's `rag_retriever` returned first user's text. Retrieval is top-8 with no threshold, so other runs' chunks appear whenever they rank in the top 8 (certain when the current run has <8 chunks). The mixing volume in E/B used hash embeddings and is not meaningful. |
| F-05 | Ingestion takes every message >200 chars, random IDs, tool name or nothing as source | C-09, C-10, E-10 (duplicates), B-11 (indexing part) | C | Medium / Medium | Same text re-researched: distinct texts in top-8 went 6, 5, 3, 1 (runs 1,2,5,10); AI prose stored with source None ("unknown"). E-10 High lowered: needs repeated identical source text. |
| F-06 | Any tool or ingestion exception aborts the run; no partial result | B-03, B-10, C-05 | C | High / High | Wikipedia ConnectionError, embedding 500, summarizer 400 each ABORT. `ToolNode` default re-raises all but invocation errors (source). |
| F-07 | Topic used unsanitised in save filename (crash on `/`; write outside `output/`) | A-04, A-05, C-04, E-04 | CC | High / High (traversal part Medium) | `CI/CD`, `TCP/IP` -> FileNotFoundError, run lost even with final text written; `../../vesc` wrote a level up. Conditional: the model must call `save_report` and pass the slash through (likely, frequency not tested). |
| F-08 | Each session rewrites history from its own stale list | C-06, D-02, E-03 | C | High / Medium | Real UI: A then B -> only `second-B`; concurrent -> only one kept; A "Delete all" then B edit -> deleted-era chat back. Local needs two tabs. |
| F-09 | History persistence fragile: corrupt = empty then overwritten; shared temp file; errors swallowed | C-07, C-08, D-10, E-13 | C | Medium / Low | Truncated file loads 0, next save leaves 1, no backup. 4 threads x100: 120 failed saves, 154 invalid reads (stress only; needs ms-level overlap). Read-only dir and 50-cap silence: code only. |
| F-10 | No timeout on LLM/embedding/Wikipedia calls, no run deadline | B-04, C-12, E-06 | C | Medium / Medium | Client `timeout=None`; my hung call was answered after 662 s and accepted. `wikipedia.py:737` has no timeout. E's High lowered: needs a stalled provider, never observed live. |
| F-11 | Stacked retries, permanent errors retried, raw error text | B-05, D-12, E-08 | C | Medium / Medium | 401/404: 5 attempts, 23-25 s; 429/500: 15 attempts, 30 s; `retry-after: 20` -> 15 attempts, 223 s. Client-side ValueError also retried (25.6 s, 0 requests). |
| F-12 | Last message is taken as the report with no validation | B-02, B-06, D-07, D-13 | CC | High / High | "The report has been saved." returned as report; empty -> `''`; `finish_reason=length` accepted; all end "complete". How often real models do this is untested. |
| F-13 | List-shaped content -> blank report, UI crash, bad history entry | B-07 | CC | Medium / Medium (High once F-14 is fixed) | Anthropic text+thinking / two text blocks -> `''`; real UI: `AttributeError: 'list' object has no attribute 'split'`, history report type `list`. Today the default Anthropic model never gets this far (F-14), and OpenAI-compatible providers normally return strings (my UI repro forced a list). |
| F-14 | Default Anthropic model rejects the app's `temperature` | B-01 | C | High / High (Anthropic only) | `ValueError ... claude-sonnet-5-5` after 25.6 s, 0 HTTP; check is in `langchain_anthropic` `_assert_valid_model_configuration`. Anthropic reference bundled with Claude Code (cached 2026-12-10) says non-default temperature is a 400 on this model and adaptive thinking is on by default. Live API not called. Not the default provider. |
| F-15 | Editor accepts truncated/partial output | B-08, D-03 | C | Medium / Medium | 1317 chars -> 18 (no `</report>`, length) and -> 32 (placeholder). B said Medium, D High: Medium, because Undo restores (20 versions). |
| F-16 | SSRF in `web_scraper` (agent and editor) | A-02 | C | High / Medium | Loopback page and redirect target returned to the model; editor put the internal page in the LLM prompt. `file://` refused. |
| F-17 | No boundary between web text and tools (prompt injection) | A-03 | CC | High / Medium | Hidden `display:none` text reaches model; tool calls run unchecked. Mechanics only: no evidence any real model obeys. Its concrete harms are F-04, F-07, F-16, F-18; do not count twice. |
| F-18 | Remote images/links in model or saved text are rendered | A-06 | C | Medium / Medium | Real Chromium fetched `/px_sidebar` on page load, `/px_report?d=secret` and `/px_log` on open; `<script>` did not run. |
| F-19 | Cross-origin websocket: devcontainer disables protection; no allowedHosts | A-10, E-23 (part) | CC | Medium / Medium | devcontainer flags: forged Origin -> 101; default: 403, but rebound Host+Origin -> 101. A's High lowered: browser delivery, DNS rebinding and Codespaces exposure are all untested. |
| F-20 | Fetch has no size cap or total deadline | A-11, E-14 | C | Medium / Low | 50 MB page: +250 MB RSS for 8000 chars; "10 s" fetch held 30 s. |
| F-21 | LangSmith traces while the app logs "disabled" | A-12 | C | Medium / Medium | Only `LANGSMITH_*` set: log says disabled, 70 kB reached my loopback endpoint incl. topic; LLM key not in payload. Needs operator to set those variables. |
| F-22 | arXiv query returns unrelated newest papers | C-02 | CC | High / High | Cause is precise: `all:a b c` behaves as OR (totalResults 1,063,115 and same top titles as explicit OR), then date sort. 0/5 matched all terms; AND or phrase 5/5 (9,318 / 6,568 hits); relevance sort 2/5. |
| F-23 | Unlocked first initialisation of Chroma | C-11, E-05 | CC | Medium / Low | Two runs 0 or 0.5 s apart on a cold process: both fail (6/6); 2 s apart: ok. Parallel `rag_retriever` fails 5/5 only if the *researcher* does it before `rag_builder`; in the reporter (after indexing) 5/5 ok. So C's "realistic 10/10" single-user trigger is uncommon. |
| F-24 | Only bound on agent loops is recursion_limit=50; exceeding it discards all | B-09, D-23, E-09 | C | Medium / Medium | Looping researcher aborts at 26 calls; R=19,Q=4: final report generated (5th reporter call) then lost. |
| F-25 | History never trimmed | B-15 | C | Medium / Low | 8 summarizer rounds: request 1.5k -> 67k chars; 378k chars total. |
| F-26 | Invalid tool-call JSON ignored and resent unanswered | B-14 | CC | Medium / Medium | Route goes to `rag_builder`; converter still sends id `call_bad`. That a provider answers 400 is Unverified. |
| F-27 | Report marked complete with no successful source | B-11 | C | Medium / Medium | Only tool call failed; made-up reference returned as a normal report. |
| F-28 | Run is tied to the script thread: Stop freezes, reload/close loses it, no cancel | D-05, D-06, E-07 | C | Medium / Medium | Stop: "Researching" and input disabled 20 s later; reload mid-run: 3 LLM calls, nothing saved. SIGTERM part not re-run. |
| F-29 | Any click during a chat edit discards it | D-04 | C | Medium / Medium | Download click: 1 LLM call, edit not applied, instruction gone. |
| F-30 | First click on "Save my edits" ignored | D-09 | C | Low / Low | click1 not saved, click2 saved. Lowered: visible disabled button, second click works. |
| F-31 | "Delete all chats": one click, and vectors/output stay | D-08, A-15 | C | Medium / Low (no-confirm part Medium local) | One click emptied history; no delete/unlink call exists for Chroma or output. |
| F-32 | Activity log does not scroll to newest line | D-11 | U | Medium / Medium (D's) | Not re-run; direct DOM measurement in D, plausible. |
| F-33 | Mobile: sidebar covers page | D-14 | U | Low / Low | Not re-run; `initial_sidebar_state="expanded"` seen in code. |
| F-34 | CLI claims report saved when nothing was | B-18, D-15, E-17, C-18 (part) | C | Low / Low | Message printed, no `output/` directory. D rated Medium: Low, report is on screen. |
| F-35 | CLI Rich markup: `[...]` in topic/error crashes or mangles | D-16 | C | Low / Low | `"arrays a[/]"` -> MarkupError; `list[int]` -> `list`. D rated Medium. |
| F-36 | CLI tracebacks and argument parsing | A-14, D-17, D-18 | U | Low / Low | `raise` after message and `parse_known_args` seen in code. |
| F-37 | Theme file git-ignored; fresh clone unreadable in dark mode | E-15 | C | Medium / Medium | My screenshot `t/dark.png`: report heading and body near invisible. |
| F-38 | Config not validated at startup; health stays ok; provider surprises | E-11, B-19, C-14 | CC (partial) | Medium / Low | Blank `MAX_RAG_CHUNKS` -> import ValueError. Health, provider selection and embedding cases not re-run. |
| F-39 | Weak redaction edges and undiagnosable logs | A-13, E-12 | U | Low / Low | Not re-run. |
| F-40 | Dependencies: floors, no lock, unused/undeclared | A-17, E-19, D-22 (pin part) | U | Low / Low | A-17's "vulnerable floors" is a `--no-deps` audit of versions a fresh install would not pick; A's Medium not supported. E's streamlit>=1.25 break not re-run. |
| F-41 | Advisories in installed packages | A-18 | U | Low / Low | pip-audit not re-run; reachability not analysed by anyone. |
| F-42 | No tests, no CI | E-20 | C | Medium / Medium | None in the tree. |
| F-43 | README does not match code (MCP/SSE, `.env.example`, clone URL, LICENSE) | C-13, E-16, E-22 (LICENSE) | C | Low / Low | grep: HTTP/SSE claim lines 17, 54; `.env.example` and LICENSE absent from tree. C's Medium lowered. |
| F-44 | Plain-HTTP arXiv/Wikipedia | A-16 | C | Low / Low | `API_URL=http://en.wikipedia.org`; arXiv http redirects to https. |
| F-45 | Link parsing: parentheses cut, extra links dropped | B-17, D-19 | C | Low / Low | `.../Foo_(bar` extracted. |
| F-46 | Supervisor output has no effect | B-16 | C | Low / Low | Supervisor says STOP; pipeline runs on. |
| F-47 | Minor MCP, citation, tool-registration, output-file, Chroma durability, UI/a11y, hygiene items | C-15, C-16, C-17, C-18, C-19, D-20, D-21, D-22, D-24, E-18, E-21, E-22, A-19 | U | Low / Low | Not re-run (includes C-15's one-off core dump). |

## Corrections to the specialist reports
1. F-22 (C-02): cause is OR semantics of the unquoted `all:` expression plus date sort, now shown by hit counts.
2. F-03: events are not simply "swapped"; cross-delivery needs the later run to outlive the earlier one's events, otherwise they are lost.
3. F-23 (C-11): the parallel-tool trigger works only before indexing (researcher turn). C's wording "realistic ... 10/10" overstates how often; E-05's two-users-at-start trigger holds.
4. F-13 (B-07): latent. Masked by F-14 on the default Anthropic model; High -> Medium until that is fixed, then it is likely immediately (thinking on by default, per Anthropic reference, not live-tested).
5. F-10: C-12 says a truly hung call was not tested; B, E and V show no timeout. E-06 High -> Medium.
6. F-15: B (Medium) and D (High) disagreed; Medium.
7. F-19 (A-10): High -> Medium; only server-side handshake is shown.
8. F-05 / F-04 (E-10, B-12): "up to 110 mentions" and cross-topic volume are artefacts of hash embeddings; the duplicate effect is real but needs identical text.
9. F-17 (A-03): a composite, mechanics only; counting it beside F-04/07/16/18 double counts.
10. Other severity reductions: D-09, D-15, D-16, C-13 Medium -> Low; A-17 Medium -> Low; A-07 local Low (C/E said Medium).
11. Notation: B and D severity pairs are local/shared, the others shared/local. Read them accordingly when merging.
12. Claims that held as stated: key reuse across runs; retry counts 5 and 15; Anthropic temperature rejection (client side); history loss and resurrection; D's harness caveat (results identical under real `streamlit run`).

## Not verified
Live providers and model behaviour frequencies; live Anthropic API; real-browser delivery of F-19; provider response to F-26; rows marked U.

## Re-run
`source t/env.sh; cd t; python fake.py 8791` (a second copy on 8793 serves `c3.py`/`app3`, 8792 the canary), then keys.py, retry.py, graph.py, anth.py, store.py, race.py, edit.py, wiki.py, arx.py, hist.py, scrape.py, ls.py, misc.py, grow.py, hang.py (8794/app4); UI: ui.py, ui2.py, ws.py, dark.py, md.py, lc.py against `streamlit run main.py` on 8691.
