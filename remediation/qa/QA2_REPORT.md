# QA 2 report: security, failure handling, AI behaviour, performance

Status: COMPLETE. (An earlier session was interrupted and the scratchpad wiped; results already obtained are recorded below.)

## Status per issue

| # | Status | Note |
|---|---|---|
| 2 | QA PASSED | 429/402: exactly 4 requests, clear stop. Hung provider is under #14 |
| 3 | QA PASSED | loops broken, report delivered |
| 4 | QA PASSED | |
| 6 | QA PASSED | against a fake Anthropic API |
| 7 | QA PASSED | including two live arXiv queries |
| 8 | QA PASSED | |
| 9 | QA PASSED | |
| 10 | QA PASSED | |
| 12 | QA PASSED | low note in N4 |
| 13 | NEEDS MORE WORK | mitigation works but introduced N1 |
| 14 | **QA FAILED** | network timers work; N1 ignores all timers; N0 at default settings |
| 15 | QA PASSED | retry counts per error type correct; see N0 for hangs |
| 16 | QA PASSED | |
| 17 | QA PASSED | tool results capped; arguments are not (N4) |
| 18 | NEEDS MORE WORK | N2 |
| 19 | QA PASSED | |
| 22 | QA PASSED | |
| 24 | QA PASSED | |
| 29 | NEEDS MORE WORK | byte cap and deadline hold; parsing time is unbounded (N1) |
| 30 | QA PASSED | real browser |
| 31 | QA PASSED | flags removed; CORS/XSRF at default (on). No devcontainer was launched |
| 32 | QA PASSED | |
| 34 | QA PASSED | |
| 40 | QA PASSED | |

NOT VERIFIABLE here: behaviour of real providers, Tavily, Brave and LangSmith; whether a real model resists injected page text.
Method: private copy of the code without `.env`, programmable loopback fake of the chat / embeddings / Anthropic APIs,
loopback attack canaries, Python 3.12.3. No paid calls.

## New defects found

### N0. MEDIUM: at default settings a hung provider is not stopped after 3 retries
- Measured with `LLM_TIMEOUT=90`, `REPORT_TIMEOUT=180`, `RUN_TIMEOUT=600` and a provider that never answers: 6 requests
  (research at 0, 92, 186, 284 s; report at 360, 542 s), 4 retry events, then at 600 s "The run reached its time limit."
  The counter restarts at "Retry 1 of 3" and the message does not say the model is not responding.
- Cause: the 4th research attempt is cut by the research-phase deadline (360 s), so `check()` raises `RunTimeout` with no
  `__cause__`; `agents/research_graph.py:219` treats that as "research timer expired" and continues to the reporter even with no sources.
- Also affects a provider that is merely slow. Fix direction: when there are no sources and the research call never got an
  answer, end the run with the model-not-responding error.
- With short values (`LLM_TIMEOUT=2`, `RUN_TIMEOUT=60`) it behaves correctly (4 attempts, 23 s), which hides the problem.

### N1. HIGH: one crafted web page freezes the whole app (regression from #13)
- `tools/custom_tools.py:36-42` (`_HIDDEN_STYLE`): the `(?:opacity|font-size)\s*:\s*0*\.?0+...` branch backtracks quadratically on `style="opacity:000...0x"`.
- `re` holds the GIL, so while it runs no timer, cancel, or other user session progresses.
- Measured on one regex call: 5k zeros 1.9 s, 10k 9.6 s, 20k 29 s, 40k 114 s. The 2 MB cap allows pages that would take days.
- End to end: a ~40 KB page, `RUN_TIMEOUT=20`, cancel pressed at 3 s: the run returned only after 113.7 s.
  With a 20 KB value, a ticker thread got 0 ticks for 25.5 s and the process froze for 28 s.
- Reproduce: serve `<p style="opacity:` + `"0"*40000` + `x">hello</p>` and let `web_scraper` fetch it.
- Fix direction: make the number match unambiguous (e.g. `(?:0+(?:\.0*)?|\.0+)`), and cap the style string length before matching.
- Makes #14 and #29 fail. The pattern is new in this change.

### N2. LOW/MEDIUM: valid-JSON but non-object tool arguments abort the run (#18)
- Tool call `arguments` of `[1,2]`, `"s"` or `5`: langchain raises `ValidationError` while parsing the reply;
  `config/runtime.py` `_classify` returns `unknown`, 0 retries: "The model call failed unexpectedly". No second try.
- If it happens in the first researcher round the whole run is lost. (Broken JSON, `""`, `null`, wrong keys, unknown name, empty id are handled.)

### N3. LOW: two tool calls with the same id both get the second call's result
- `agents/tool_loop.py` keys `answers` by call id.

### N4. LOW: small items
- `tools/safe_http.py` `is_public_address` accepts `fec0::1` (deprecated site-local), `5f00::/16`, `3fff::/20`, `192.88.99.0/24` as public.
- A lone surrogate in tool arguments makes the next model request fail to encode (`UnicodeEncodeError`).
- 100 tool calls per turn or very large tool arguments are not trimmed from history (request reached 214k chars); only tool results are capped.
- Embedding quota: 4 attempts then the run continues from excerpts; the warning does not say it was a quota problem.
- `redact()` does not match `SECRET_KEY=abc` (environment values are still removed by literal match).

## Evidence by issue (results so far)

### #2 rate limit / quota, #15 retry policy
- Chat 429 and 402: exactly 4 requests (1 + 3 retries), 3 retry events, `QuotaError` with a plain message. Same for 429 after research, 429 only on reporter, 429 inside the summariser tool, edit, Anthropic 429, HTTP 200 with error body 429.
- 500/503/529: 4 requests then "provider unavailable". 401/403/400/404: 1 request. `retry-after: 2` honoured (0, 2, 4, 6 s). Cancel during a 30 s backoff returned in 1.5 s.
- CLI 429: exit 1, plain message, no provider payload in output.
- Unreadable answers (no choices, `{}`): 2 requests (1 retry), by design.
- Hung provider at default settings: see N0.

### #3, #16 tool errors and loops
- Identical call forever: stopped after 4 researcher rounds, report delivered. Alternating a/b: 5 rounds. Different args forever: 8 rounds. Unknown tool / broken JSON forever: 3 rounds. Tool that always raises: switched off after 3 failures. Reporter looping: stopped after 5 rounds, then one call without tools. All delivered a report with a warning.

### #14 timers
- Hung LLM (`LLM_TIMEOUT=2`): 4 attempts, `RunTimeout` in 23 s. Hung reporter: excerpt report with warning. Hung edit: `RunTimeout` in 22 s. Hung embeddings (index or query): excerpt fallback, run completes. Cancel during hung LLM / embeddings: 1.5 s.
- Web page (hang, body drip, header drip, TLS hang, blackhole, DNS hang), Wikipedia, Tavily, arXiv, Brave: each returned at `WEB_TIMEOUT=2` with a clean error string. Run with 8 hanging tool calls finished in 8.4 s.
- Empty / null content, chatter, empty embedding data: clean error or excerpt report.
- FAILS for CPU-bound work: see N1.

### #8, #9, #10, #24 isolation and concurrency
- Cold start with 12 threads, then 5 rounds of 20 concurrent runs, then 6 fresh-process cold starts of 6 runs, mixed providers and distinct keys: no crossed events, chats, report content or embedding keys; 0 leftover collections; no failures.

### #4 filenames
- `../../etc/passwd`, absolute paths, backslashes, `..`, empty, NUL, newline, `.env`, `~root`, long multi-byte, surrogate, RLO: all stayed inside `output/`, max 179 bytes, no overwrite.

### #12 SSRF
- Loopback in every notation (short, decimal, hex, octal, IPv6 mapped/compatible/NAT64/6to4/Teredo), private and metadata ranges, userinfo, non-http schemes, redirects to loopback/file/userinfo, DNS rebinding, mixed A records, `http_proxy` set, edit-path links: all refused; 0 canary hits.

### #6 Anthropic temperature
- Payload keys `model, messages, max_tokens`; full run against a fake `/v1/messages` sent no temperature. OpenAI path keeps it.

### #7 arXiv
- Terms joined with AND, stop words dropped, narrower fallbacks. Two live queries returned on-topic papers with https links.

### #13 prompt injection (mitigation)
- display/visibility/opacity/font-size/offscreen/hidden/aria/comment/template/noscript removed; visible text kept. Survive (documented residual): class/stylesheet hiding, white text, zero height, CSS escapes, closed `<details>`, opacity 0.01.
- Reporter only has `rag_retriever`; no `save_report`; tool results and passages wrapped in random tags; system prompt has the rule. But the hiding filter causes N1.

### #17, #19, #22
- #17: history plateaued at about 45k chars with large results every round; reporter request 6.7k (see N4 for arguments).
- #19: warning in report and UI for no result, tool error, empty JSON, summariser only, citation only, refused page. Invented link raises a warning.
- #22: duplicates, errors, "no result" and model text are not indexed; chunk source is the URL.

### #32 tracing
- 9 variable combinations: the app's notice matched what LangChain would do in all of them.

### #34 config validation
- `abc`, `-5`, `nan`, `inf`, `0`, `2.5`, empty, bad `LOG_LEVEL`, bad `LLM_PROVIDER`: warning and default, or a clear error. No crash.

### #40 redaction, HTTPS
- No keys, topics, paths, provider payloads or tracebacks in captured logs of the fault runs; DEBUG log file with a hostile provider message had no leak. No plain-http API URL in product code.

### #31 devcontainer
- The disabling flags are gone from the start command.

### Added after the rebuild
- #29: endless page read stopped at the 2 MB cap (9 s parse, +260 MB RSS for tag-dense HTML); 200 MB gzip bomb bounded (2.3 s, no growth); PDF, image, binary-as-text and `br` refused.
- #30: real browser run with images, reference images, raw `img`/`iframe`/`style`, images in topic, instruction, edit summary and activity log: 0 requests to the canary, 0 off-app requests.
- #2 in the UI: quota message after 1.3 s, chat input enabled again.
- N1 check: the original `tools/custom_tools.py` has no hidden-style regex, so this is a new defect.
- N2 check: after sources were gathered, the same bad arguments only end research early with a warning; in round 1 the run is lost.
- Hung provider at defaults divided by 10 (backoffs not scaled): clear `RunTimeout` after 3 attempts in 34.5 s. Exact-default run: see N0.

---

## Round 2 (re-verification of the fixes)

Fresh private copy without `.env`; Python 3.12.3 (lock venv) and 3.11.11 for the parser; loopback fakes and canaries;
real Chromium for the UI. This section replaces the round 1 status table.

### Final status

| # | Status | Round 2 evidence |
|---|---|---|
| 2 | QA PASSED | 429/402: 4 requests (3 retries), clear stop; also reporter-only, edit, HTTP 200 with error body |
| 3 | QA PASSED | identical, varied, unknown tool, broken JSON, non-object, 100 calls per turn, reporter loop: all end with a report |
| 4 | QA PASSED | round 1; filename code not part of these fixes |
| 6 | QA PASSED | fake Anthropic API with the new subclass: no temperature |
| 7 | QA PASSED | round 1 |
| 8, 9, 10, 24 | QA PASSED | 4 rounds of 20 concurrent runs, distinct keys/topics: nothing crossed |
| 12 | QA PASSED | `fec0::1`, `5f00::1`, `3fff::1`, `192.88.99.1` now refused; public v4/v6/NAT64 still allowed |
| 13 | QA PASSED | mitigation; low bypasses below (N7) |
| 14 | QA PASSED | N0 and N1 fixed; see observations |
| 15 | QA PASSED | 500: 4 requests; 401/400: 1 |
| 16 | QA PASSED | |
| 17 | QA PASSED | 100 huge calls x 8 rounds: largest request 99k chars (was 214k) |
| 18 | QA PASSED | `[1,2]`, `"s"`, 5, true, 1.5, `[]`, NaN, deep nesting, args sent as object/list, Anthropic non-object input: run continues |
| 19, 22, 30, 31, 32, 34 | QA PASSED | round 1; not changed in substance |
| 29 | QA PASSED | parser is bounded; one codec case remains (N6) |
| 40 | QA PASSED | `SECRET_KEY=`, `AWS_SECRET_ACCESS_KEY=` now redacted |

### Round 1 defects
- **N0 fixed.** Real defaults, provider never answers: 4 requests (0, 92, 186, 284 s), stop at 375 s with "The model provider did not respond in time (tried 4 times)".
- **N1 fixed.** The reproduction page now takes 0.00 s (3.12) / <0.25 s with 2 MB (3.11). About 40 hostile 2 MB inputs on each Python: worst 3.1 s (3.12), 5.2 s (3.11, the parse budget), longest process freeze 0.2 s.
- **N2 fixed, N3 fixed** (duplicate and empty ids get their own answers), **N4 fixed** (all items, including the quota wording for embeddings).

### `tools/page_text.py`
- Real pages against the previous BeautifulSoup extraction: 0-0.4 % of words missing on 10 of 13. The rest (arXiv 8 %, GitHub 8 %, Streamlit docs 15 %) was in content the page marks hidden (`hidden`, `aria-hidden`, `display:none`); arXiv title, authors and abstract are present.
- Hidden-text stripping: all the usual forms removed on 3.11 and 3.12 alike. The private `_pending` attribute is guarded with `getattr`; both parser variants were exercised (Debian 3.12.3 has it, 3.11.11 does not).

### ChatOpenAI / ChatAnthropic subclasses
Normal calls, retries, error bodies and tool calls behave. A reply with `function: null` or a non-list `tool_calls` still ends the run without a retry (info; broken provider output).

### QA 1's four low defects
| Defect | Status | Evidence |
|---|---|---|
| Sign-in lock | QA PASSED | 200 wrong attempts from other addresses: correct password accepted in 0.00 s. 100 parallel from one address: 1 checked, 99 refused. Browser: wrong password refused |
| Concurrent edits | QA PASSED | 10 simultaneous starts: 1 job, 1 paid call; two browser tabs: second told to resend, text still visible. Manual save during an edit: request kept in the chat |
| Stale manual save | QA PASSED | browser: draft kept, newer report shown, warning; a second deliberate save replaces |
| Delete all during a run | QA PASSED | browser: other tab shows "Stopped because all chats were deleted", no chat or file appears later; 60 randomised races: 0 orphan files or chats |

Note: all users behind one reverse proxy, and all local users, share one sign-in slot.

### Remaining defects (all low)
- **N5.** A lone surrogate in the model's report makes saving fail: `storage/history.py` insert raises `UnicodeEncodeError`, the raw codec message is shown, the report is lost, and the file already written to `output/` is left behind (`app/jobs.py`, `history.add` handles only storage errors). Reproduce: fake model returns report text containing `\ud800`. Fix: apply `clean_text` to the report.
- **N6.** A page declaring `charset=punycode` decodes in quadratic time (`tools/page_text.py` `decode`): 200 KB 2 s, 1 MB 110 s. It does not freeze the app and the tool timeout returns, but the thread keeps using a CPU and cannot be cancelled. Fix: allow-list charsets.
- **N7.** Hidden text still passes with `content:'/*';display:none` (comment stripper cuts inside a string), more than 20,000 characters of padding before `display:none`, a second empty `style` attribute, or `<div hidden/>`. Mitigation-only area; class-based hiding already passes.
- **N8.** Text loss in unusual markup: a hidden `p`/`li`/`td` without an end tag also drops the following visible siblings.

### Observations
- With sources already gathered and a provider that then hangs (real defaults), the run makes 4 research and 2 report requests and delivers source excerpts at 600 s. Reasonable, but the reporter tries again after the researcher's 3 retries.

### Not verifiable
Real providers, Tavily, Brave, LangSmith, a real reverse proxy, and whether a real model resists injected text.

---

## Round 3 (N5-N8)

Fresh private copy without `.env`, own test cases, loopback fake model, Python 3.12.3 and 3.11.11. No product code edited.

| Defect | Status | Evidence |
|---|---|---|
| N5 lone surrogate in report | **PASS** | Surrogates in report, thoughts, tool arguments and final note: saved to history and file, log events clean. AI edit (summary and report), rejected edit reply, edit with a link: saved and encodable. Manual edit: Streamlit itself rejects a message holding a raw surrogate, so the box cannot deliver one. A surrogate arriving in a *source* is still a problem: see N9 |
| N6 slow codecs | **PASS** | punycode, idna, unicode_escape, utf-7, zlib and junk names, 2 MB, by header and `<meta>`: none over 1 s. Every allowed charset round-trips except UTF-32 (info below) |
| N7 hidden-text bypasses | **PASS** | All four round 2 cases plus 9 variants removed; visible look-alikes kept. CSS escapes (`disp\lay:none`, `display:\6eone`) still pass, as in earlier rounds (residual) |
| N8 text loss after hidden unclosed elements | **PASS** | 17 cases correct. 6,000 generated well-formed documents with omitted end tags: visible text identical to html5lib (nothing lost, nothing leaked) |

### Regression checks
- **Real pages:** 13 saved pages give the same word counts and the same differences from BeautifulSoup as in round 2.
- **Hostile 2 MB input:** worst 4.9 s (3.12) and 5.1 s (3.11), which is the 5 s parse budget cutting off; longest process freeze 0.26 s. A flood of `<p>` does use 4.7-4.9 s, as the engineer said.
- **Memory:** largest peak growth in my cases 327 MB (one tag with very many attributes) on 3.12, 207 MB on 3.11. I did not reproduce 495 MB; inputs and the way of measuring differ. Several such pages parsed at once would add up.
- **`tests/`:** 129 passed (3.12).
- **MCP wording:** tool names unchanged (`arxiv_search_mcp`, `format_citation_mcp`, `brave_search_remote_mcp`); new descriptions read correctly.

### Remaining defects
- **N9, LOW:** a lone surrogate inside a tool result (possible from the JSON of a search API) is cleaned in the message to the model but not in the collected source: `agents/tool_loop.py`, `_record` passes the raw `result` to `extract_sources`. Indexing and the report request then fail with `UnicodeEncodeError`, so the model's report is replaced by source excerpts and "The model call failed unexpectedly". The run completes and saves. Fix: clean the source text, title and URL.
- **Info:** a CLI topic with bytes that are not UTF-8 (`main.py $'bad \xff topic'`) ends in a traceback, including while printing the error.
- **Info:** a page in UTF-32 with a byte order mark is read as UTF-16 and refused as binary.
- **Info:** on invalid tag soup the parser and a browser-grade parser often disagree (615 of 6,000 random documents lose some text, 44 show hidden text). Expected for a tree-less parser on broken markup; hidden-text stripping remains a mitigation, not a guarantee.

No new defect above low severity.

### Addendum: N9 verified (PASS)
`agents/tool_loop.py` `_record` now cleans the raw result and each source's URL, title and text. End to end through jobs and history (fake model, private copy without `.env`): surrogates in a plain string, in a JSON string as `\udXXX` escapes (object, list, papers), in a dict, in a snippet-only item, and in the HTTP JSON read by the real `wikipedia_search` and `tavily_search`. In each, the model's report was produced, indexed (5 embedding calls), saved to history and file, with no surrogate left in any request and no warning. `tests/`: 129 passed.
