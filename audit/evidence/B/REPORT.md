# Specialist B: orchestration, AI reliability, failure policy

Scope: `agents/research_graph.py`, `agents/report_editor.py`, `config/llm.py`, `config/settings.py`.
Method: the private app copy run against a scripted loopback fake (OpenAI chat/embeddings and Anthropic
`/v1/messages`) on 127.0.0.1:8741. No paid calls, no real keys, no edits to the real project.

**Versions that matter** (audit venv; `requirements.txt` only sets lower bounds): langchain-openai 1.8.11,
openai 3.76.1, langchain-anthropic 1.9.3, anthropic 2.25.0, langgraph 1.3.6, tenacity 9.2.1.
The user's installed versions were not checked.

**What the fake cannot tell you:** how often real models show the behaviours scripted here, and how live
providers react to the requests. "Confirmed" means the app's behaviour, given that model behaviour, was executed.

## How to re-run
```
cd agents/B/tests
source ../../../harness/env.sh
$VENV/bin/python fake.py &          # port 8741, note the PID
LOG_LEVEL=CRITICAL $VENV/bin/python t1_retries.py      # attempts per error type (~40 s)
  t2_long.py      hang + Retry-After (~13 min)      t3_loops.py     loops, budget, history growth
  t4_reporter.py  final-report correctness          t5_failures.py, t5b.py  stage failures
  t6_editor.py    editor                            t7_ui.py, t7_cli.sh, t10.py  what the user sees
  t8b.py          Anthropic + provider selection    t9_concurrency.py
```

## Severity notation
`local / shared` where the two assumptions differ; a single value otherwise.

---

## Findings

### B-01 Anthropic provider fails on every research run and every edit with its default model
- Category: provider integration. **Severity: High.** Confidence: Confirmed (client side).
- Where: `config/llm.py:67` (default `claude-sonnet-5-5`), `config/llm.py:196-201`; temperatures passed at `research_graph.py:136-137` (0), `:319` (0.3), `report_editor.py:144` (0.2), `tools/custom_tools.py:100` (0).
- Expected: selecting Anthropic with the pre-filled model produces a report.
- Actual: the first call (supervisor) raises before any HTTP request; the error is then retried 5 times.
- Reproduce: `t8b.py`.
```
UI default anthropic model: claude-sonnet-5-5
[default model, research] FAILED ValueError: `temperature` is not supported for claude-sonnet-5-5 at non-default values. after 25.8s
[default model, edit]     FAILED ValueError: (same) after 23.0s; HTTP requests sent=0
```
- Root cause: the app always sends a non-default temperature. `ChatAnthropic._assert_valid_model_configuration` rejects it for this model. Anthropic's migration guide (platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) says to omit `temperature`/`top_p`/`top_k` on current models, so an older library is not expected to help (live API not tested).
- Impact: one of the four advertised providers is unusable out of the box, after a ~25 s wait.
- Fix: do not pass `temperature` to Anthropic (or only for models that accept it). Also handle B-07, which appears as soon as this is fixed.
- Validation: per provider, one smoke test that builds each role's model with the default model ID and invokes it against a stub; assert no `temperature` in the Anthropic payload.

### B-02 The report shown to the user can be a one-line "I saved it" message instead of the report
- Category: AI output correctness. **Severity: High.** Confidence: Confirmed for the scripted behaviour; real-model frequency not tested.
- Where: `research_graph.py:357-358` (prompt: call `save_report`, then "return the full report text in your final message"), `:390` (only the last message's text becomes `report`), `:420-421`.
- Expected: the UI/CLI show the report that was written.
- Actual: any report text in an earlier turn (message content or `save_report` arguments) is discarded.
- Reproduce: `t4_reporter.py` R1-R3, `t7_ui.py` U3.
```
[R1 report only in save_report args, then a confirmation] report='The report has been saved to ./output/. Let me know if you need changes.'
[R2 report + save_report in same turn, then a confirmation] report='I have saved the report.'
[R3 save_report then empty final]                          report=''
[U3 UI] st.error=[]  session.report='I have saved the report.'  history_entries=1
```
- Root cause: correctness depends on the model writing the whole report twice.
- Impact: the product's main output is replaced by a confirmation, saved to history as a success. The full text survives only in `output/`, which the UI never exposes. Re-emitting it also doubles output cost.
- Fix: do not let the model own persistence. Remove `save_report` from the reporter and save from code after the graph; or take `report` from the `save_report` arguments / the longest report-shaped assistant message, and validate that the required headings exist.
- Validation: run R1-R3; `report` must contain the full text.

### B-03 An exception inside a tool kills the whole run and discards all research
- Category: failure isolation. **Severity: High.** Confidence: Confirmed.
- Where: `research_graph.py:448,451` (`ToolNode` with default `handle_tool_errors`, which only returns schema errors to the model and re-raises the rest); `tools/custom_tools.py:149-156`; `rag_retriever`, `text_summarizer`, `wikipedia` have no try/except.
- Expected: a failed tool returns an error message the model can work around.
- Actual: the graph raises; nothing is returned or saved.
- Reproduce: `t4_reporter.py` R11/R12, `t5_failures.py` F4-F6.
```
R11 topic "AI/ML trends 2026" -> FileNotFoundError: './output/ai/ml_trends_2026_...md'   (after research and reporter call)
R12 report ALREADY written, then save_report(topic="CI/CD") -> same, report lost
F4  text_summarizer LLM call returns 400 -> OpenAIInvalidRequestError, run failed (5 attempts, 23 s)
F5  Wikipedia ConnectionError (simulated by patching wikipedia.search) -> run failed
F6  output dir not writable (simulated) -> PermissionError, run failed
```
- Root cause: relying on the ToolNode default; topic used unsanitised in a file name (path safety itself belongs to the security specialist).
- Impact: ordinary topics containing "/" (AI/ML, CI/CD, TCP/IP) can fail at the last step, if the model passes the topic through. One optional source being down fails everything.
- Fix: `ToolNode(..., handle_tool_errors=<returns a short error string>)`; slugify the file name; make saving non-fatal.
- Validation: F4-F6 and R11 must finish with a report.

### B-04 No timeout on any LLM or embedding request; no run deadline; no cancel
- Category: availability. **Severity: Medium / High.** Confidence: Confirmed.
- Where: `config/llm.py:196-211`, `:237-244` (no `timeout=`); `research_graph.py:520`; `main.py:871` (UI polls forever).
- Expected: bounded per-call and per-run time.
- Actual: LangChain passes `timeout=None` to the SDK, which switches off the SDK's own 600 s default.
```
openai-compat: client.timeout=None  http timeout=Timeout(timeout=None)
anthropic:     client.timeout=None
embeddings:    client.timeout=None
t2_long (LLM endpoint accepts, never answers): after 720s: hang thread still blocked=True
```
- Impact: one stalled connection hangs the run indefinitely; the UI stays in "Researching", there is no stop button, and each such run holds a thread.
- Fix: set `timeout` (for example 60-120 s) and `max_retries` explicitly in both factories and embeddings; add a wall-clock budget per run and a cancel flag checked between nodes.
- Validation: `beh:hang` must fail within the configured budget.

### B-05 Retry policy: permanent errors are retried, transient ones are multiplied 3x5
- Category: retry/cost. **Severity: Medium.** Confidence: Confirmed.
- Where: `config/settings.py:35-51` (tenacity retries every `Exception`, 5 times) on top of the SDKs' own `max_retries=2`.
- Measured, one `invoke_llm_with_retry` call (`t1_retries.py`):

| Failure | HTTP attempts | Seconds | Should retry? |
|---|---|---|---|
| 400, 401, 402, 403, 404, 413, 422 | 5 | 27 | No |
| Anthropic 400, 401 | 5 | 30 | No |
| 200 with non-JSON body / `{"error":…}` / `choices: []` | 5 | 27 | At most once |
| 408, 409, 429, 500, 502, 503, 529, dropped connection | **15** | 34-36 | Yes, about 3 |
| Client-side `ValueError` (B-01) | 0 | 23-26 | No |
| Embeddings 429 / 401 (not wrapped by tenacity) | 3 / 1 | 1.4 / 0.2 | Yes / No |

- `Retry-After` is honoured inside every SDK attempt:
```
429 + Retry-After: 60, ONE call: finished OpenAIRateLimitError after 626.3s (15 HTTP attempts by the same policy)
```
  SDK source says hints up to two minutes are honoured, which gives about 10 x 120 + 23 = 1223 s for one call (computed, not measured).
- Impact: a wrong API key takes ~27 s to report; on a rate-limited free model (the project's default, and recent real runs ended in `OpenAIRateLimitError`) each failing call spends 15 requests of the quota.
- Fix: one retry layer only. Retry 408/409/429/5xx/connection errors, 2-3 attempts, total deadline, fail fast on the rest.
- Validation: `t1_retries.py` attempt counts.

### B-06 Truncated, empty, refused or malformed final answers are reported as success
- Category: output validation. **Severity: High.** Confidence: Confirmed.
- Where: `research_graph.py:382-391`, `:416-421`, `:520-522`; `main.py:907-911`.
- `finish_reason`, `invalid_tool_calls` and content length are never checked (`t4_reporter.py`, `t7_ui.py`).
```
R4 empty completion                 -> report=''   'complete'
R5 finish_reason=length             -> report='# Real Report\n\n## Executive Summary\nSolar panels conv'  'complete'
R6 content_filter refusal           -> report="I can't help with that."
R7 save_report args cut mid-JSON    -> report=''   invalid_tool_calls=1
U4 (UI, empty)                      -> st.error=[]  report=''  history_entries=1   (no report, no message at all)
U6 (UI, truncated)                  -> saved to history as a normal report, no warning
```
- Impact: silent wrong or blank results; blank ones leave the user with nothing to act on.
- Fix: after the graph, require `finish_reason == stop`, no `invalid_tool_calls`, non-empty text with the required headings; retry once, else show a clear error and keep the partial draft marked as incomplete.
- Validation: R4-R7 must surface an error or a visible "incomplete" warning.

### B-07 List-shaped message content empties the report, crashes the UI and CLI, and is persisted
- Category: provider compatibility. **Severity: High.** Confidence: Confirmed.
- Where: `research_graph.py:390` (non-str -> `""`); `main.py:908-911` (fallback assigns the list to `report`), `:972` (`.split()`); `main.py:136-139` (CLI).
- `report_editor.py:67-72` already handles this shape; the graph does not.
```
A2 Anthropic two text blocks   -> report=''  content_type=list
A3 Anthropic thinking + text   -> report=''  content_type=list
U5 UI  -> AttributeError: 'list' object has no attribute 'split'; history_entries=1
C2 CLI -> TypeError: Input data should be a string, not <class 'list'>
t10  fresh session, click the saved chat -> same AttributeError again
```
- Impact: run cost spent, raw traceback in the page, and a history entry that crashes every time it is opened ("New chat" still works).
- Trigger: any response with several content blocks. Anthropic documents that current models may start responses with `thinking` blocks (live behaviour not tested).
- Fix: one `_as_text` helper (text blocks only) used in the graph; never assign non-strings to `report`; validate on history load.
- Validation: A2/A3 give the text; U5 renders.

### B-08 The editor accepts truncated or partial output and overwrites the report with it
- Category: editor parsing. **Severity: Medium.** Confidence: Confirmed.
- Where: `report_editor.py:75-81` (`(?:</report>|$)`, first-match tags), `:144-150` (no `finish_reason` or size check).
```
E1 finish_reason=length, no </report>       ACCEPTED, 1245 -> 23 chars
E2 "[... rest of the report unchanged ...]" ACCEPTED, 1245 -> 38 chars
E3 report text contains "</report>"         ACCEPTED, cut at that point
E4 summary mentions "<report>"              ACCEPTED, report starts "intro.</summary>"
E5 code-fenced body                         ACCEPTED with the fences
E7 refusal inside the tags                  ACCEPTED, report = the refusal
```
- Impact: silent loss of report content with a success summary. Undo (20 versions) limits the damage if the user notices. The editor must re-emit the whole report within `max_tokens=8192`, the same cap the reporter writes under, so long reports are at direct risk of E1.
- Fix: reject `finish_reason != stop` and a missing closing tag; take the last `</report>`; warn or confirm when the new text is much shorter than the old and the instruction did not ask for that; longer term, edit by section.
- Validation: `t6_editor.py` E1-E4, E7 rejected.

### B-09 One shared recursion budget: exceeding it discards everything, including a finished report
- Category: loop control. **Severity: Medium.** Confidence: Confirmed.
- Where: `research_graph.py:520` (`recursion_limit=50`), `:408-421`.
- Loops do terminate, but only through this global limit. There is no per-agent round cap, no tool-call cap and no token budget. Researcher + reporter share **22 tool rounds**.
```
researcher never stops -> 25 researcher calls, GraphRecursionError
reporter never stops   -> 24 reporter calls,  GraphRecursionError
R=18 Q=4 OK | R=19 Q=4 FAIL | R=22 Q=0 OK | R=23 Q=0 FAIL
  (in both FAIL cases the reporter's final report had already been generated, then was thrown away)
one response with 100 tool calls -> all 100 executed (100 extra LLM calls), no limit
U1 UI: "Recursion limit of 50 reached ... set the `recursion_limit` config key. For troubleshooting, visit: https://docs.langchain.com/..."  history_entries=0
```
- Impact: a thorough or looping model loses the whole run; the message is library text the user cannot act on.
- Fix: count rounds per agent and force the next phase (unbind tools) when reached; cap tool calls per turn; set the recursion limit above the sum as a backstop only.
- Validation: looping fake ends with a report and a "research was cut short" notice.

### B-10 No partial results, checkpoint or model fallback for late failures
- Category: recovery. **Severity: Medium.** Confidence: Confirmed.
- Where: `research_graph.py:464` (compiled without checkpointer), `:483-487`, `:510-522`; `main.py:857,904`.
- `F1`: 429 starting at the reporter -> 15 attempts, run fails, research discarded. `F2/F3`: embeddings 429/401 at `rag_builder` -> run fails after research (3/1 attempts).
- The user sees the raw provider error (`Error code: 429 - …`), no stage, no retry button, no history entry.
- Fix: persist state per node and allow resume; if RAG fails, hand the reporter the tool results directly; map errors to plain messages; optional second model.
- Note: whether the default OpenRouter embedding model is usable on a zero-credit account is not tested.

### B-11 A report is produced and marked complete when every research source failed; model prose is indexed as source material
- Category: grounding. **Severity: Medium.** Confidence: Confirmed.
- Where: `research_graph.py:278-286` (ingests any message over 200 chars, whatever its type), `:521`.
```
t5b: web_scraper error, arXiv unreachable, Brave unconfigured
     report='# Report\n\n## References\n- https://made-up.example/paper'   last event 'Research pipeline complete!'   no failure notice
F8:  researcher made no tool call; rag_retriever returned
     "[Chunk 1 | Source: unknown] | My own unsupported claim: panels are 99% efficient..."
```
- Root cause: no check that any source was gathered; `AIMessage`, `HumanMessage` and tool error strings are all ingested (supervisor and researcher text, over 200 chars, get source "unknown").
- Impact: ungrounded or invented text looks cited and is then presented back to the reporter as retrieved evidence.
- Fix: ingest only successful `ToolMessage`s (excluding `rag_retriever` output); stop or warn when there are none; verify reference URLs against fetched ones.

### B-12 A new topic retrieves chunks from earlier topics
- Category: context contamination (cross-reference with the vector-store owner). **Severity: Medium / High.** Confidence: Confirmed.
- Where: `research_graph.py:273-286` with `rag/retriever.py:35-46,120-122` (one persistent collection, no run filter).
- `F9`: a "medieval history" run received the previous solar-panel run's chunk from `rag_retriever`.
- Fix: per-run collection or `run_id` metadata filter.

### B-13 Progress callback is process-global: concurrent runs cross wires
- Category: concurrency. **Severity: Low / High.** Confidence: Confirmed.
- Where: `research_graph.py:42,45-52,506-507,524`.
```
A events: 2  ['start', 'node_start']           (A never gets 'complete')
B events: 15                                    B event carrying A text: {'type':'thought', ..., 'A-PRIVATE-THOUGHT about SECRET-TOPIC-OF-USER-A'}
```
- Fix: pass the callback through the graph config or a `ContextVar`.

### B-14 Malformed tool arguments are silently skipped and leave an unanswered tool call in history
- Category: protocol handling. **Severity: Medium.** Confidence: Confirmed that the request is sent; live provider rejection **not tested**.
- Where: `research_graph.py:408-413` (only `tool_calls` checked, not `invalid_tool_calls`).
- `R8`: researcher emits `{"url": ` -> routed straight to `rag_builder` (research skipped, no notice), and the reporter request contains `assistant tool_calls ids=['call_2_0'] tool responses=[]`.
- The OpenAI contract requires a tool message for each id, so a real endpoint is expected to answer 400, which B-05 would retry 5 times and then fail the run.
- Fix: answer every invalid call with an error `ToolMessage` and loop back.

### B-15 History is never trimmed; every turn resends every tool result
- Category: cost/context. **Severity: Medium.** Confidence: Confirmed (sizes in characters).
- Where: `research_graph.py:128,229-233,360-364`.
- 8 summarizer rounds of 8000 chars + 4 RAG queries: request size grows 0.7k -> 62k (researcher) -> 84k (reporter); **719k input chars** over 14 calls (roughly 180k tokens, estimate).
- The reporter receives the whole raw history and also retrieves the same text again through RAG. With a smaller-context model this ends in a 400, retried 5 times (B-05), with no recovery.
- Fix: give the reporter only topic + retrieved chunks; compress or drop old tool output; budget tokens.

### B-16 The supervisor LLM call has no effect on control flow
- Category: design/cost. **Severity: Low.** Confidence: Confirmed.
- Where: `research_graph.py:153-191`, `:396-405` (routes on `phase` only; the node runs once).
- `R14`: supervisor answers "STOP... abort the workflow" and the pipeline runs normally.
- Impact: an extra call, latency and failure point (a failure there fails the run), and the README-style "routing brain" claim does not hold.
- Fix: remove it, or have it make a structured decision that is actually read.

### B-17 Link handling in the editor
- **Severity: Low.** Confirmed (`t6_editor.py`). `report_editor.py:34,57-64,126-133`.
- `.../Mercury_(planet)` is fetched as `.../Mercury_(planet`.
- Links 6+ are dropped without telling the user.
- A PDF (binary garbage) and a script-only page (empty text) are both reported as "Read".
- Fix: balance parentheses; report skipped links; require a text content type and a minimum amount of text.

### B-18 CLI says the report was saved when it was not
- **Severity: Low.** Confirmed (`t7_cli.sh` C1: message printed, `output/` does not exist). `main.py:144`.
- Fix: print the path returned by an actual save.

### B-19 Provider/config selection surprises
- **Severity: Low.** Confirmed (`t8b.py`). `config/llm.py:108-148`, `config/settings.py:23,26`.
- `LLM_MODEL` applies to an auto-selected provider (an OpenRouter model ID sent to OpenAI).
- `EMBEDDING_MODEL` is honoured only when `LLM_PROVIDER` is set, and never for UI runs (`make_config`), so CLI and UI use different collections from one `.env`.
- A `GOOGLE_API_KEY` present for another purpose selects Gemini.
- Only some placeholder styles are detected (`sk-or-v1-xxxxxxxx` counts as a real key).
- `MAX_SEARCH_RESULTS=abc` crashes at import with a bare `ValueError`; `MAX_RAG_CHUNKS=0` is accepted.

---

## Failure policy matrix
The middle columns describe **current** behaviour; the last column is the recommendation. All rows tested unless marked.

| Failure | Current behaviour (tested?) | Severity | Retry? | Fallback? | Continue? | Stop scope | User response | Recommended policy |
|---|---|---|---|---|---|---|---|---|
| Missing API key | Fails before any request (yes) | Info | No | No | No | Run | Clear message (CLI adds a traceback) | Keep; drop the CLI traceback |
| 401/403/404/400/402/413 | 5 attempts, 27 s (yes) | Medium | Yes (wrong) | No | No | Run | Raw provider error | Fail fast, plain message naming the setting |
| 429 | 15 attempts; ~10 min with Retry-After 60 (yes) | Medium | Yes | No | No | Run | Raw error | 2-3 attempts, honour Retry-After within a deadline, then fallback model |
| 5xx / 529 / dropped connection | 15 attempts, 34 s (yes) | Medium | Yes | No | No | Run | Raw error | 3 attempts, then fallback model |
| Provider never answers | Waits forever (yes) | Medium/High | No | No | No | Hangs | Spinner, no cancel | Per-call timeout + run deadline + cancel |
| 200 with error / empty `choices` / bad JSON | 5 attempts (yes) | Low | Yes | No | No | Run | `IndexError` / `JSONDecodeError` text | 1 retry, then plain message |
| Embedding failure | 3 attempts (429), 1 (401) (yes) | Medium | SDK only | No | No | Run, research lost | Raw error | Report from tool results without RAG |
| LLM failure at reporter | Run fails (yes) | Medium | per above | No | No | Run, research lost | Raw error | Checkpoint + resume |
| Tool returns error string (scraper, arXiv, Brave) | Model sees it (yes) | Info | No | Model's choice | Yes | Tool | None | Also show in activity log |
| All research tools fail | Report anyway, "complete" (yes) | Medium | No | No | Yes | None | None | Stop or label as unsourced |
| Tool raises (wikipedia, save, RAG, summarizer) | Run fails (yes; RAG-tool case code-reading only) | High | Only inside summarizer | No | No | Run | Raw exception | Return error to model; saving non-fatal |
| Unknown tool name | Error message to model (yes) | Info | Model | - | Yes | Call | None | Keep |
| Schema-invalid arguments | Error message to model (yes) | Info | Model | - | Yes | Call | None | Keep |
| Malformed JSON arguments | Call dropped, phase ends (yes) | Medium | No | No | Skips ahead | Phase | None | Error ToolMessage, loop back |
| Endless tool calls | GraphRecursionError (yes) | Medium | No | No | No | Run | Library text | Per-agent cap, then force an answer |
| Empty final answer | Blank "success" (yes) | High | No | No | Yes | None | Nothing | Retry once, then error |
| `finish_reason=length` / content filter | Accepted (yes) | High | No | No | Yes | None | None | Continue or mark incomplete |
| List content | Blank report, UI/CLI crash (yes) | High | No | No | No | UI | Traceback | Normalise content |
| Editor: no `<report>` | Rejected, old report kept (yes) | Info | No | - | Yes | Edit | Clear message | Keep; 1 automatic retry |
| Editor: truncated/partial | Overwrites report (yes) | Medium | No | Undo | Yes | None | "Updated" | Reject, keep old |
| Editor: LLM error | Old report kept (code-reading; `edit_report` raising was tested) | Info | Yes | No | Yes | Edit | "Could not update the report: …" | Keep, apply B-05 |
| Link fetch fails | Marked, model told not to guess (code-reading) | Info | No | - | Yes | Link | Warning per link | Keep |

## Checked and fine
- Both agent loops terminate (through the global limit, see B-09).
- Unknown tool names and schema-invalid arguments are returned to the model and the run completes.
- The editor rejects output without a `<report>` section and empty output.
- Missing key and unsupported `LLM_PROVIDER` give clear messages; no request is sent without a key.
- The UI leaves the "running" state after a failed run.
- The Anthropic tool loop works with a model that accepts `temperature` (`claude-sonnet-4-5`, fake).
- The default OpenRouter model is in the public model list (checked 2026-12-29) with tool support, 262k context, price 0. `max_completion_tokens` 32768 covers the requested 8192.

## Not tested
- Live providers: real model behaviour frequencies, report quality, latency, price, whether endpoints reject B-14's request, whether the live Anthropic API matches the library for B-01, Gemini/OpenRouter parameter compatibility (`max_completion_tokens`), OpenRouter embeddings availability.
- Tavily tool behaviour (no key).
- Token counts (characters measured only).
- Isolation of the per-run `ContextVar` LLM config under concurrent runs (code-reading: it looks correct).
- Behaviour with the user's own installed library versions.
