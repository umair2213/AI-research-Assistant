# Specialist E: performance, scalability, DevOps/reliability, code quality

Tested: working-tree copy (`$S/base`) and a fresh clone of HEAD `10af84d` (= local `origin/main`).
Python 3.12.3 (3.11.11 for the version check). LLM and embeddings: loopback fake. No real provider, no `.env` read.

`S=/tmp/claude-1000/s/196745769850/scratchpad`, `E=$S/agents/E`. Scripts in `$E/scripts`, output in `$E/results`.

## How to re-run

```
$S/venv/bin/python $E/scripts/fake_perf.py --port 8721 &     # stateless fake (own, so concurrent runs can't eat each other's replies)
$E/scripts/run.sh <script.py> [args]                          # fake creds, cwd = $E/app
$E/scripts/chroma_race.sh ; $E/scripts/bad_env.sh ; $E/scripts/cli_test.sh
```
`fresh_clone.sh` and `theme_and_minver.py` need `$E/freshvenv` (deleted to save disk):
`python3 -m venv $E/freshvenv && $E/freshvenv/bin/pip install -r $E/clone/requirements.txt`;
min-version test also needs `pip install --target $E/st145 streamlit==1.45.0`, run with `EXTRA_PP=$E/st145`.

**Load profile is an assumption** (no requirements exist): 1/4/8/16 simultaneous runs, 100 sequential runs, store up to 20k chunks, 50 saved chats.

Severity is given as shared / local where they differ.

---

## Findings

### E-01 Embeddings use whichever API key created the cached store
- Category: concurrency / config isolation. **High (shared) / Medium (local)**. Confirmed.
- `rag/retriever.py:36-49` (cache keyed only by provider + embedding model); embedding function built at `config/llm.py:237`.
- Expected: each run uses its own key, as `run_research` documents ("config applies to every node and tool of this run only").
- Actual: chat calls use the run's key; embedding calls use the first run's key for the life of the process.
- Repro: `run.sh key_cache.py`. Evidence:
```
run by alice: result=ok requests={('chat','alice'):5, ('embed','alice'):2}
run by bob:   result=ok requests={('chat','bob'):5,   ('embed','alice'):2}
-- alice revokes her key; bob uses his own valid key --
run by bob:   result=AuthenticationError requests={('chat','bob'):3, ('embed','alice'):1}   (repeats on every later run)
```
- Impact: user A is billed for B's usage; B's text is embedded under A's account; a revoked/exhausted first key breaks every later run until restart. Local: a key changed in the sidebar never reaches embeddings.
- Root cause: module-level cache that captures a credential.
- Fix: cache only the Chroma client; build the embedding function per run (or include a key hash in the cache key).
- Validation: run the script; every embed request must carry the caller's key and the revoke case must succeed.

### E-02 One global progress callback: sessions receive each other's events
- Concurrency / isolation. **High (shared) / Low (local, two tabs)**. Confirmed (library and UI).
- `agents/research_graph.py:42, 45-52, 506-524`.
- Expected: each run's events go to its own UI. Actual: the last run to start takes all events; the first to finish sets the callback to `None` for everyone.
- Repro: `run.sh isolation.py 4 0.1`; UI: `run.sh ui_reliability.py`.
```
run0: events=2  complete=0 {'TOPIC0':1}
run3: events=34 complete=0 {'TOPIC3':5,'TOPIC0':4,'TOPIC1':4,'TOPIC2':4}
UI: alice's panel mentions ALICE=1 BOB=0 (frozen); bob's panel mentions ALICE=2 BOB=3
```
(`results/two_tabs_bob_live.png`). Events include topic text, tool arguments and model "thoughts".
- Root cause: `global _status_callback`. Note `llm_config` already uses a `ContextVar` correctly.
- Fix: `ContextVar` or pass the callback through LangGraph `RunnableConfig`.
- Validation: each run gets exactly its own events including `start` and `complete`.

### E-03 Saved chats silently lost when two tabs/sessions are open
- Data integrity. **High (both)**. Confirmed (UI, sequential runs, no timing needed).
- `main.py:621-622` (history loaded once per session), `:924-926`, `:694`, `:944-952` (whole file rewritten from that stale copy).
- Repro: `run.sh ui_history.py`.
```
after 'WARMUP' finished,       history.json = ['WARMUP']
after 'USER1-FIRST' finished,  history.json = ['WARMUP','USER1-FIRST']
after 'USER2-SECOND' finished, history.json = ['WARMUP','USER2-SECOND']
```
- Impact: finished research (paid for) disappears permanently. Also an edit/delete in an old tab overwrites newer chats (code-reading for those two paths).
- Fix: reload-merge-write under a file lock keyed by chat id, or SQLite.
- Validation: same script lists all three chats.

### E-04 A failing `save_report` aborts the whole run; a "/" in the topic is enough
- Reliability. **High (both)**. Confirmed for the tool call; how often a real model passes the topic verbatim is not tested (the reporter prompt tells it to call `save_report` with the topic).
- `tools/custom_tools.py:141-148`; `ToolNode` does not catch ordinary exceptions.
- Repro: `run.sh tool_crash.py`.
```
topic='CI/CD pipelines':        WHOLE RUN ABORTED: FileNotFoundError: './output/ci/cd_pipelines_...md'  [llm calls=2]
output/ not writable:           WHOLE RUN ABORTED: FileExistsError  [llm calls=2]
```
(Missing argument and unknown tool name are handled fine.)
- Impact: all research and LLM spend lost at the last step. (Path handling also has a security side; specialist scope elsewhere.)
- Fix: sanitise the filename to `[a-z0-9_-]`; catch errors and return them as tool output; a save failure must never discard the report.
- Validation: both cases finish with a report.

### E-05 Concurrent first use of the vector store crashes runs
- Concurrency. **Medium (shared) / Low (local)**. Confirmed, highly reproducible.
- `rag/retriever.py:40-49` (unlocked check-then-create of `chromadb.PersistentClient`).
- Repro: `chroma_race.sh`. With 2 runs released together on a cold process, both failed in every trial (also at 1.2 s start offset; 3 s offset passed). 4 and 8 runs: often 1 to 5 failures.
```
N=2: {0: "KeyError: './chroma_db'", 1: "AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'"}
N=8: ... "ValueError: Could not connect to tenant default_tenant. Are you sure it exists?"
```
- Scope: only the first initialisation; `after_race.py` shows later runs in the same process succeed. Real-world odds depend on two users reaching indexing within the init window right after a restart (window measured ~0.2 s for the constructor alone).
- Impact: research lost after LLM calls were paid.
- Fix: `threading.Lock` around client/store creation; create at startup.
- Validation: `chroma_race.sh` all `ok`.

### E-06 No timeout on any LLM or embedding call
- Reliability. **High (shared) / Medium (local)**. Confirmed.
- `config/llm.py:193-244` (no `timeout=` passed; LangChain passes `None` to the SDK, which disables the SDK's 600 s default).
- Repro: `run.sh retries.py` then `run.sh hang.py`.
```
chat: sdk client.timeout: None | httpx timeout: Timeout(timeout=None)
t=60s finished=False / t=300s finished=False / t=620s finished=False
result: {'r':'ok','t':661.7}      (waited the full 660 s server delay)
```
- Impact: a stalled provider leaves the UI "Researching" indefinitely with controls disabled and no cancel.
- Fix: explicit timeout (for example 120 s) and a run-level deadline.
- Validation: `hang.py` with delay above the timeout fails at the timeout.

### E-07 Runs cannot be cancelled and are lost on tab close, reload or shutdown
- Reliability / cost. **Medium (both)**. Confirmed for tab close and SIGTERM.
- `main.py:839-931` (result is stored only by the script thread; worker is a daemon).
- Repro: `run.sh ui_reliability.py`.
```
LLM calls made after closing: 4 (full run = 4)    saved history: no CLOSED-TAB entry
SIGTERM: server exited rc=0 after 0.7s; the in-progress run is gone, no log line says it was interrupted
```
- Impact: tokens keep being spent for a result nobody can see; a browser refresh loses the run.
- Fix: persist results in the worker; keep a run registry with cancel; log interrupted runs on shutdown.
- Validation: close tab mid-run; chat appears on reopening.

### E-08 Retry stacking: 15 requests for one failing LLM call; auth errors retried
- Reliability / cost. **Medium (both)**. Confirmed.
- `config/settings.py:35-52` (tenacity 5 attempts, any exception) on top of SDK `max_retries=2`.
```
HTTP 401/404: 5 attempts, gave up after 23.1s
HTTP 429/500: 15 attempts, gave up after ~30s   (fake sends retry-after: 0; real Retry-After waits would be added)
```
- Impact: wrong key/model takes 23 s to report; rate limits are hammered (PROJECT_UNDERSTANDING notes real runs ending in rate-limit errors).
- Fix: one retry layer; retry only 408/429/5xx/connection errors; honour Retry-After.
- Validation: 401 gives 1 request; 429 gives at most 5.

### E-09 No budget for the agent loop; hitting the limit discards everything
- Cost / reliability. **Medium (both)**. Confirmed with a fake that always calls a tool; real-model likelihood not tested.
- `agents/research_graph.py:520` (`recursion_limit: 50` is the only bound).
- `run.sh limits.py loop`:
```
GraphRecursionError: Recursion limit of 50 reached
LLM calls=26 total_prompt_chars=2,395,164 largest_prompt_chars=190,438   (8 KB page per call)
```
- Fix: cap researcher iterations (for example 8) then continue to indexing/report; trim tool history.
- Validation: looping fake still yields a report with a bounded call count.

### E-10 The shared, never-cleared vector store degrades results as it grows
- Scalability / AI quality. **High (shared) / Medium (local)**. Confirmed with fake embeddings.
- `rag/retriever.py:70-93` (random ids, no dedup), `:120-129` (no filter); `agents/research_graph.py` `rag_builder_node` re-ingests every run.
- `run.sh soak.py 25` (same source each run, distinct paragraphs):
```
run  1: top8 distinct texts=8/8 ; run 2: 4/8 ; run 5: 2/8 ; run 10 and 25: 1/8
```
- Cross-run mixing: `isolation.py` shows other runs' chunks in a run's RAG context (up to 110 mentions). With real embeddings unrelated topics rank lower, but nothing excludes them. The duplicate effect does not depend on the embedding model (identical text gives identical vectors).
- Growth (`run.sh store_growth.py`, 1536-dim): 1k=23 MB, 5k=83 MB, 20k=309 MB disk; RSS 152 to 303 MB; query 2.5 to 3.7 ms. About 15.5 MB per 1000 chunks, unbounded. Latency is not the problem.
- Fix: per-run collection or `run_id` filter; content-hash ids; retention.
- Validation: 10 repeats still give 8 distinct chunks, none from other runs.

### E-11 Bad configuration is found late or crashes; health check stays "ok"
- DevOps. **Medium (shared) / Low (local)**. Confirmed.
- `config/settings.py:23,26` (`int()` at import); no startup validation.
- `bad_env.sh`, `run.sh health.py`:
```
MAX_RAG_CHUNKS=  (blank) / =eight, MAX_SEARCH_RESULTS= : import-time ValueError
MAX_RAG_CHUNKS=0 or -1         : run fails after 4 paid LLM calls
CHROMA_PERSIST_DIR unusable    : run fails after 3 paid LLM calls
/_stcore/health -> b'ok' while the page shows a traceback with server file paths, and with no API key
```
`LLM_PROVIDER` typo and missing/placeholder key give clear errors before any call (good).
- Fix: validate all settings and directory writability at startup with defaults and clear messages; set `client.showErrorDetails=false` for shared use; add a readiness check.

### E-12 Errors cannot be diagnosed from the logs; some failures are not logged at all
- Observability. **Low-Medium**. Confirmed.
- `config/logging_setup.py` (tracebacks removed, messages only at DEBUG), `main.py:550-551` (`except OSError: pass`).
- The E-04 crash logs exactly: `ERROR | app.graph | run=... | run failed after 1.2s: FileNotFoundError` (no node, file or line). Unwritable `sessions/` produces no error and no log line (`history_growth.py`), so chats vanish on restart unnoticed.
- At DEBUG the same message contains `./output/ci/cd_...md`, i.e. topic text, contrary to the module's "Never: topics" statement.
- No metrics, token/cost accounting or tool timing for Wikipedia/Tavily (code-reading). Run id correlation across threads works.
- Fix: log a path-stripped frame list (module:line), log persistence failures, record token usage.

### E-13 A corrupt history file is treated as empty, then overwritten
- Data integrity. **Low**. Confirmed at function level. `main.py:534-552`.
- `history_growth.py`: truncated JSON -> `[]`; after next save the original content is gone.
- Fix: rename to `history.corrupt-<ts>.json` and warn.
- Related: worst case 50 chats x 20 undo versions is 8 to 32 MB, rewritten on each change (save 58 to 251 ms). Tolerable.

### E-14 Scraper loads whole response; "10 s timeout" is per read, not total
- Performance / reliability. **Medium (shared) / Low (local)**. Confirmed (loopback). `tools/custom_tools.py:66-80`.
```
page=5 MB  -> 8000 chars returned, peak RSS +107 MB
page=20 MB -> 8000 chars returned, 10.4s, peak RSS +427 MB
'10s timeout' fetch with a byte every 4s took 44.0s
```
- Impact: a few large pages in concurrent runs can exhaust memory; a slow server can hold a run indefinitely.
- Fix: stream with a byte cap (about 2 MB), check content type, wall-clock deadline.

### E-15 Theme config is git-ignored: a fresh clone in OS dark mode is unreadable
- Deployability. **Medium**. Confirmed (screenshot `results/theme_dark.png`). `.gitignore:70` ignores `.streamlit/`.
- Fresh clone has no `.streamlit/config.toml` (which sets `base="light"`). With dark browser preference the report, sidebar labels and chat placeholder are near-white on near-white. Affects clones and Codespaces.
- Fix: commit `config.toml` (ignore only `secrets.toml`). Validation: screenshot from a clone in dark mode.

### E-16 README does not match reality
- Docs. **Low**. Confirmed.
- L64 placeholder clone URL `yourusername/...`; L15, L45, L128 have missing words ("Tavily real-time search,  lookup", "QueryRun"); no Python version; no mention of Gemini/Anthropic, sidebar keys, `report_editor.py`, `llm.py`, logging variables, `sessions/`.
- The working tree has an **uncommitted deletion of `.env.example`**; if committed, step 2 `cp .env.example .env` fails. It works at HEAD.
- Everything else executed in a fresh clone + fresh venv worked (see "Checked and fine").

### E-17 CLI says the report was saved when nothing was saved
- Correctness. **Low**. Confirmed (`cli_test.sh`). `main.py:144`.
- `Report also saved to ./output/ directory` with `output/ exists: no` (saving depends on the model calling `save_report`). CLI runs are also not added to chat history.
- Fix: save deterministically in code and print the real path.
- Note: CLI errors also print a 123-line traceback (`main.py:125` re-raises); Ctrl+C prints a traceback (exit 130).

### E-18 Data directories depend on the current directory
- DevOps. **Low**. Confirmed. `./chroma_db` and `./output` are CWD-relative, `sessions/` and `logs/` script-relative. Running the CLI from `$E/elsewhere` created `chroma_db` there while the log went to the app directory.
- Fix: resolve all from the project root or one `DATA_DIR`.

### E-19 Dependencies: no lockfile, wrong lower bounds, unused and undeclared packages
- **Medium (deployment) / Low (local)**. Confirmed. `requirements.txt`.
- All `>=` except `fastmcp==3.2.4`; a fresh install resolves 170 packages to whatever is current. No lockfile.
- `streamlit>=1.25.0` is false: with 1.45.0 the page dies with `TypeError: ButtonMixin.button() got an unexpected keyword argument 'width'`. `pip install -r` will not upgrade an already-satisfied old version.
- `tavily-python` unused (nothing imports or requires it); `tiktoken` not imported (arrives via `langchain-openai`). `tenacity` and `langchain-core` imported but undeclared.
- `langchain-community` emits a sunset DeprecationWarning; used for Wikipedia and a dead Tavily fallback (`tools/builtin_tools.py:15-20`).
- Fix: tested lockfile, real minimums, drop/declare.

### E-20 No tests and no CI
- **Medium**. Confirmed (0 test files). Critical paths needing tests, in order:
  1. Two concurrent `run_research` calls: events, keys, store init (E-01, E-02, E-05).
  2. History persistence across sessions and with a corrupt file (E-03, E-13).
  3. Tool failures must not abort a run; filename sanitising (E-04).
  4. Graph end-to-end with a fake model, including a looping model (E-09).
  5. RAG ingest/retrieve dedup and scoping (E-10).
  6. `report_editor._parse` / `extract_urls`; `redact()`; config selection (`env_config`, `make_config`); settings validation.
  7. Streamlit `AppTest` smoke test for start, edit, undo.
  The fake server here is enough to build 1 to 5 offline.

### E-21 Code quality (triaged)
- **Low**. `results/{ruff,mypy,vulture,radon}.txt`.
- Matters: `streamlit_app` cyclomatic complexity 64 (grade F), about 350 lines of CSS inline, UI + persistence + CLI in one 1093-line file; global mutable state (root of E-01/E-02).
- Dead code: unused imports `subprocess`, `sys` (`mcp_client.py:16-17`); `Settings.LANGCHAIN_TRACING_V2` unused; `_ls_client` never used after creation; `stdio_client_spike.py` not imported; Tavily fallback branch; duplicated tool-call preview loop in researcher and reporter.
- Type hints wrong but harmless at run time: `build_research_graph() -> StateGraph` returns a compiled graph; `list[tool]`.
- mypy's 35 errors are mostly library stub noise (ChatOpenAI aliases); `research_mcp_server.py:75-86` could raise on empty XML fields (caught by the client wrapper). ruff's 189 long lines and typing-style items are cosmetic. vulture's tool `description/args_schema/_arun` hits are false positives. radon maintainability is A for all files.

### E-22 Repository hygiene
- **Low**. Confirmed. `brag-output/` is 130 MB of video/frames tracked (628 of 675 files); fresh clone 201 MB with a 75 MB `.git`. Third-party `.agents/` skill and `skills-lock.json` vendored. README says MIT but there is no LICENSE file.

### E-23 Devcontainer
- **Info**. Code-reading only (container not built). CORS and XSRF disabled in `postAttachCommand` (security scope); no `.env`/secrets step; installs streamlit twice with `--user`; references a non-existent `packages.txt`; `apt upgrade` on content update if it ever exists; theme missing (E-15). No Dockerfile, process manager or restart policy, so there is no defined deployment beyond `streamlit run`.

---

## Checked and fine
- Startup: `import main` 2.5 s, ~140 MB RSS; Streamlit health up in about 1 s.
- Per-run overhead with an instant fake LLM: ~0.16 s; graph build 16 ms; local MCP call 6 ms. First run 2.5 s.
- Warm process, 1 s per LLM call, 1/4/8/16 concurrent runs: all succeeded, wall 5.3 to 5.9 s, peak RSS 209 MB, 22 threads.
- 100 sequential runs: threads stay at 1 afterwards, fds 19 to 22 (stable), no socket leak; RSS 201 to 250 MB (slow growth, store also growing; longer plateau not checked).
- Chat calls kept the correct per-run key and model under concurrency (the `ContextVar` config works for chat).
- Fresh clone of HEAD + fresh venv (3.12): install succeeded (~3 min, 1.2 GB), `pip check` clean; three README component commands worked (python.org and arXiv with generic query); MCP server answered `initialize` and `tools/list`; CLI ran. Python 3.11.11 (devcontainer version): install, import and graph build OK.
- Missing argument / unknown tool name handled gracefully. SIGTERM exits cleanly in 0.7 s.

## Not tested / limits
- Real providers: latency, cost, rate limits, model behaviour (how often E-04/E-09 trigger).
- Devcontainer build; Windows/macOS; Anthropic path end to end (first-use ONNX embedding download); Tavily/Brave; CLI and UI sharing a store across processes; runs beyond 100 / stores beyond 20k chunks.
- Dependency vulnerability scan (left to the security specialist).

## Housekeeping
Nothing written in the real project (only reads, `git log/diff/ls-files/clone` with `GIT_OPTIONAL_LOCKS=0`). Fake server and Streamlit instances I started are stopped. Large caches/venvs in my workspace removed.
