# Specialist C report: data stores, RAG, MCP, integrations

Date 2026-12-29. Scope: `rag/retriever.py`, `mcp_server/`, `tools/builtin_tools.py`, `chroma_db/`, `sessions/history.json`, `output/`.
Nothing in the real project was modified. Paths below are relative to the project root.

## How to re-run

```
cd /tmp/claude-1000/s/196745769850/scratchpad/agents/c
source ../../harness/env.sh
$VENV/bin/python fake_c.py 8751 &     # fake LLM/embeddings + HTTP proxy that fakes arXiv and Wikipedia
cd app && LOG_LEVEL=CRITICAL $VENV/bin/python ../tNN_*.py
```
`common.py` gives every script a throwaway Chroma directory. `t08`, `t09`, `t09b` call the public arXiv API (generic queries); run them with `env -u http_proxy -u https_proxy`. `t14_chroma.py` takes a mode argument (race, multiproc, growth, kill, open).
"shared" = UI reachable by others; "local" = one trusted user on localhost.

## Summary

| ID | Severity shared / local | Status | Title |
|---|---|---|---|
| C-01 | High / Medium | Confirmed | First user's API key stays cached in the vector store and serves every later run |
| C-02 | High / High | Confirmed (real arXiv) | arXiv search returns unrelated newest papers |
| C-03 | High / Medium | Confirmed | One knowledge base for all runs and users: content leaks into other reports |
| C-04 | High / High | Confirmed | A topic containing `/` crashes the run at the final save |
| C-05 | High / High | Confirmed | Any failing tool or store call aborts the run; all research is lost |
| C-06 | High / Medium | Confirmed | Concurrent sessions overwrite each other's saved chats; deleted chats come back |
| C-07 | Medium / Medium | Confirmed | Unreadable history is treated as empty, then overwritten |
| C-08 | Medium / Low | Confirmed | Shared temp file: concurrent saves are lost silently and can expose invalid JSON |
| C-09 | Medium / Medium | Confirmed | Knowledge base only grows: duplicates, self re-ingestion, error text |
| C-10 | Medium / Medium | Confirmed | Chunks carry no URL, so provenance is lost |
| C-11 | Medium / Medium | Confirmed | Two first-time store accesses in parallel both fail (10/10 runs) |
| C-12 | Medium / Medium | Confirmed (Wikipedia), inspected (LLM/embeddings) | No timeouts on Wikipedia, embedding or LLM clients |
| C-13 | Medium / Medium | Confirmed | README claims about MCP and RAG do not match the code |
| C-14 | Low / Low | Confirmed | Embedding configuration changes mishandled |
| C-15 | Low / Low | Confirmed | Corrupt or multi-process Chroma: no recovery, stale reads, one process crash |
| C-16 | Low / Low | Confirmed | MCP server and wrappers: weak error handling |
| C-17 | Low / Low | Confirmed | Citation formatter produces wrong citations |
| C-18 | Low / Low | Confirmed | `output/`: silent overwrite, partial files, false "saved" message |
| C-19 | Low / Low | Confirmed | Tool registration: wrong tool name in prompt, Brave offered without a key |

---

## C-01: API key cached process-wide inside the vector store
- Category: security / data isolation. Severity: shared **High** (arguably Critical if strangers can reach the UI), local **Medium**. Confirmed.
- Where: `rag/retriever.py:36-49` (cache keyed only by collection name), `config/llm.py:229-244` (key baked into the embeddings client).
- Expected: each run embeds with its own key; `main.py` tells the user a typed key "is kept in this browser session only".
- Actual: the first run's embeddings client, with its key, is reused by all later runs in the process.
- Repro: `t01_key_cache.py reuse` and `t01_key_cache.py poison`.
- Evidence (Authorization header seen by the fake server):
```
user-B: entered key=sk-FAKE-userB-...   chat used userB   embeddings used sk-FAKE-userA-...
operator(.env)                          chat used .env    embeddings used sk-FAKE-userA-...
--- first user typed a bad key:
user-B(good key):  embeddings used sk-BOGUS-userA-...  FAILED AuthenticationError 401
operator(.env):    embeddings used sk-BOGUS-userA-...  FAILED AuthenticationError 401
```
- Impact: other people's usage is billed to user A; user A's text quota is consumed; one mistyped or revoked key breaks research for everyone until the server restarts. Single-user case: correcting a mistyped sidebar key does not help, the app keeps returning 401. The same applies to a rotated `.env` key only after restart (expected there).
- Root cause: client object with a credential cached under a key that omits the credential.
- Fix: do not cache the embedding function with the store. Cache only the Chroma client, and build the `Chroma` wrapper per run (cheap), or key the cache by a hash of the API key and evict on auth errors.
- Validation: run A then B with different keys; B's embedding requests carry B's key. Run a bad key then a good key; the second succeeds.

## C-02: arXiv search returns unrelated papers
- Category: functional / AI quality. Severity: **High** in both. Confirmed against the public API.
- Where: `mcp_server/research_mcp_server.py:49-55`.
- Expected: papers about the query.
- Actual: `search_query=all:retrieval%20augmented%20generation&sortBy=submittedDate` matches loosely (terms are not all required) and sorts by date, so the newest submissions come back.
- Repro: `t09_relevance.py`, `t09b_cause.py`.
- Evidence (0 of 5 mention all query words, for both queries tried):
```
'retrieval augmented generation' -> "Resummed Power Corrections in Deeply Virtual Compton Scattering with Nuclei", "Evo4D: ... 4D Worlds for Video Generation", ...
'LangGraph multi-agent systems'  -> "...", "Rigidity of actions of lattices in split p-adic groups and a derivative growth gap", ...
Reference (AND + relevance)      -> "Ragas: Automated Evaluation of Retrieval Augmented Generation", "...LangGraph+CrewAI", ...
```
  `sortBy=relevance` with the app's expression is better but still mixed; AND with date sort is better but still mixed.
- Impact: the academic source of every report is mostly noise. It is indexed into the shared store (C-03) and can be cited under "Recent Developments & Papers".
- Fix: build `all:t1 AND all:t2 ...` (or a quoted phrase with fallback) and use `sortBy=relevance`; filter by date separately if recency matters. Also use `https`.
- Validation: fixed set of queries; each result's title or abstract must contain the key terms.

## C-03: One knowledge base for every run and user
- Category: data isolation / report accuracy. Severity: shared **High**, local **Medium**. Confirmed.
- Where: `rag/retriever.py:42-48, 117` (one persisted collection, no metadata filter).
- Expected: a report draws on the current run's research.
- Actual: retrieval searches everything ever ingested, across users, topics and restarts.
- Repro: `t02_isolation.py`.
- Evidence: `run 2 (other user) rag_retriever returned Alice's text: True`.
- Impact: one user's scraped material (which may include private URLs they pointed the agent at) can appear in another's report; unrelated or stale facts contaminate reports; anything malicious scraped once stays retrievable forever (persistent prompt injection).
- Fix: collection per run (delete afterwards), or tag chunks with run/user id and filter on it; if long-term memory is wanted, make it explicit and scoped.
- Validation: two runs with disjoint sentinels; run 2 retrieval never contains run 1's sentinel.

## C-04: Topic containing "/" crashes the run at the save step
- Category: reliability. Severity: **High** in both. Confirmed end to end. (Path traversal aspect belongs to the security specialist.)
- Where: `tools/custom_tools.py:143-145`.
- Repro: `t03_failures.py` ("save_report, topic contains '/'"), `t06_output.py`.
- Evidence: `RUN ABORTED FileNotFoundError: ... './output/tcp/ip_congestion_control_....md'`. A NUL character raises `ValueError`.
- Impact: topics such as "CI/CD", "TCP/IP", "AC/DC" fail after all research and LLM spend whenever the reporter calls `save_report`, which its prompt instructs it to do. The report is lost.
- Root cause: only spaces are replaced; the exception is not caught.
- Fix: slugify to `[a-z0-9_-]` with a fallback name; catch `OSError`/`ValueError` in the tool and return an error string.
- Validation: the same run with topic "TCP/IP" returns a report and writes one file inside `output/`.

## C-05: Any tool or store failure aborts the whole run
- Category: reliability / failure recovery. Severity: **High** in both. Confirmed.
- Where: `agents/research_graph.py:448,451` (`ToolNode` defaults), `:273-286` (no handling around ingestion). LangGraph's default handler re-raises everything except argument errors.
- Repro: `t03_failures.py`, `t03b.py`.
- Evidence:
```
embedding service 500 at rag_builder      -> RUN ABORTED InternalServerError (3 embed attempts)
embedding 500 during rag_retriever        -> RUN ABORTED
wikipedia returns 503 non-JSON            -> RUN ABORTED JSONDecodeError
LLM 400 inside text_summarizer            -> RUN ABORTED
./output not a directory                  -> RUN ABORTED FileExistsError
chroma dir not writable                   -> RUN ABORTED InternalError: Permission denied
```
- Impact: minutes of research and paid LLM calls are discarded; there is no checkpoint or partial report. The RAG step is optional to report quality (the reporter already holds all messages, see C-13), yet its failure is fatal.
- Fix: `ToolNode(..., handle_tool_errors=True)` or per-tool try/except; wrap ingestion and continue without RAG on failure; consider a checkpointer.
- Validation: each injected fault above yields a report, with the fault noted in the activity log.

## C-06: Saved chats: lost updates and resurrection
- Category: data integrity / isolation. Severity: shared **High**, local **Medium** (two tabs are enough). Confirmed with the real UI code under Streamlit `AppTest`.
- Where: `main.py:621-622` (history snapshot loaded once per session), `:544-551` (whole list written back), `:690-695` (delete all), `:943-952`.
- Repro: `t04_history.py`.
- Evidence:
```
after Alice's research  disk: ['alice topic']
after Bob's research    disk: ['bob topic']          <- Alice's saved chat is gone
after s1 'Delete all chats'  disk: []
after s2 saves anything      disk: ['secret project', 'unrelated']   <- deleted chat is back
```
  A new visitor also sees, opens and can delete everyone's chats (no authentication).
- Impact: permanent silent loss of reports and undo history; "delete" is not reliable.
- Fix: SQLite (one row per chat, scoped by user), or at least reload-merge-write under a file lock keyed by a chat id rather than list position.
- Validation: the two-session script keeps both chats and deleted chats stay deleted.

## C-07: Corrupt or unreadable history is silently replaced
- Category: data integrity. Severity: **Medium** in both. Confirmed.
- Where: `main.py:534-541` returns `[]` for any read or parse error; next `_save_sessions` overwrites.
- Repro: `t04_history.py` ("corrupt history file"): file truncated by 20 bytes, UI shows no chats and no warning, one more research leaves `['three']` only; no backup exists.
- Also: entries are only checked for truthiness. `{"topic": 123, "report": "r"}` crashes the whole UI at startup (`TypeError: object of type 'int' has no len()`, `main.py:678`). Entries filtered out by the loader are dropped permanently on the next save.
- Also: save failures are swallowed (`main.py:550-551`); with the directory read-only the sidebar shows the chat as saved, with no error.
- Fix: rename a bad file to `history.json.corrupt-<ts>` and warn; validate types; surface save errors.
- Validation: truncated file leaves a backup and a visible warning.

## C-08: Fixed temp file name breaks the atomic write
- Category: concurrency. Severity: shared **Medium**, local **Low**. Confirmed with a stress test (real-world frequency needs saves within milliseconds of each other).
- Where: `main.py:547-549` (`history.tmp` shared by all writers, no lock, no fsync).
- Repro: `t05_writers.py`.
- Evidence:
```
4 concurrent threads:   saves=600 silently_failed=253 observer_reads=339 observer_saw_invalid_json=150
4 concurrent processes: saves=600 silently_failed=133 observer_reads=507 observer_saw_invalid_json=56
```
  A session loading during such a moment gets `[]` and will overwrite the file (C-07). The final file was valid in this test.
- Related (Confirmed): a lone surrogate in a report raises `UnicodeEncodeError`, which is not an `OSError`, so it is not caught; old file stays intact.
- Fix: `tempfile.NamedTemporaryFile(dir=..., delete=False)` + `fsync` + `os.replace`, under a lock; or SQLite.
- Validation: same stress test gives zero failed saves and zero invalid reads.
- Not tested: power-loss durability (no fsync; code reading only).

## C-09: Knowledge base grows without bound and pollutes itself
- Category: data quality / capacity. Severity: **Medium** in both. Confirmed.
- Where: `agents/research_graph.py:278-286` ingests every message over 200 characters; `rag/retriever.py:81-87` uses random ids, no dedupe, no retention.
- Repro: `t02_isolation.py`, `t02b_dump.py`, `t14_chroma.py growth`.
- Evidence:
```
same research 6 times: top-8 retrieval has only 3 distinct texts
a run that only consults rag_retriever adds +4/+5 chunks; after 3 runs 14 of 22 chunks are source 'rag_retriever'
"[WebScraperTool ERROR] Could not fetch ..." is indexed as research data
60 runs of ~30k chars: 2220 chunks, 20 MB on disk (64-dim fake vectors; real vectors are larger)
```
  LLM prose (supervisor and researcher answers) is indexed too, so model claims come back later as "sources".
- Also (Confirmed, direct call only): a single ingest of 8M characters fails, `Batch size of 9412 is greater than max batch size of 5461`; tool output caps make this unlikely in the pipeline. Invisible to users: nothing in the UI clears the store.
- Fix: ingest only successful `ToolMessage`s from source tools (never `rag_retriever`, errors or AI text); ids = hash(source+chunk); retention or per-run collections; batch inserts.
- Validation: repeat runs leave the chunk count unchanged; no chunk has source `rag_retriever`.

## C-10: Source URLs are not stored
- Category: functional / AI grounding. Severity: **Medium** in both. Confirmed.
- Where: `agents/research_graph.py:283`.
- Actual: `source` is the tool name (`web_scraper`, `tavily_search`) or empty (shown as "unknown") for AI messages, never the URL, although `rag/retriever.py:76` documents "URL or tool name".
- Evidence: `sources={'None': 8, 'rag_retriever': 14}`; `[Chunk 1 | Source: unknown]`.
- Impact: retrieved chunks cannot be cited; the report's References section depends on the model's memory of the conversation, or invention.
- Fix: carry URL/title metadata from each tool (artifact or structured output) into the chunk.
- Validation: each retrieved chunk header shows the URL it came from.

## C-11: Race on first initialisation of the vector store
- Category: concurrency. Severity: **Medium** in both (fails only during the first initialisation after a start; a retry works). Confirmed.
- Where: `rag/retriever.py:39-49` (unlocked check-then-create).
- Repro: `t16_parallel_tools.py` (realistic: the model issues two `rag_retriever` calls in one turn in the first run after start), `t15b.py`, `t14_chroma.py race`.
- Evidence: `10/10 RUN ABORTED` (`AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'` or `KeyError: '<persist dir>'`). Two threads fail if they start within about 1.3 s (initialisation time); `after: ... ok`.
- Impact: whole run lost (with C-05). The same applies to two users starting at once after a deploy.
- Fix: a `threading.Lock` around creation, or create one client at startup.
- Validation: `t16` succeeds 10/10.

## C-12: No timeouts on several network calls
- Category: reliability. Severity: **Medium** in both.
- Where: `tools/builtin_tools.py:59` (the `wikipedia` library calls `requests.get` with no timeout), `config/llm.py:205-211, 237-244`.
- Evidence: Confirmed: a Wikipedia response stalled 45 s was waited for in full (`blocked 45s`). Inspected on the client objects: `embedding client timeout: None`, `chat client timeout: None`, `max_retries: 2` (plus 5 tenacity attempts for chat). A truly hung connection was not held open indefinitely in a test.
- Also: the Wikipedia library uses `http://en.wikipedia.org`, and arXiv is called over `http://` (it redirects to https; the first request with the query is cleartext).
- Impact: a run can hang with no way to cancel (UI buttons are disabled while running).
- Fix: explicit `timeout=` on LLM and embedding clients; wrap Wikipedia with a timeout; overall run deadline.
- Validation: stalled fake endpoint produces an error within the budget.

## C-13: Documentation claims that the code does not implement
- Category: documentation / architecture. Severity: **Medium** in both (the README presents the project as a showcase of these skills and "production-grade").
| README claim | Reality | Status |
|---|---|---|
| "Remote MCP Server, Brave Search via remote MCP (HTTP/SSE)" (lines 17, 54) | Plain REST GET to Brave (`mcp_client.py:122-198`). No MCP, no SSE. | Code reading + wrapper test |
| `get_local_mcp_tools()` "Connects to local MCP server" (line 140) | Imports the server file and calls functions (`mcp_client.py:32-69`). No MCP protocol; schema validation is skipped. Re-executes the module on every call (~7 ms). | Confirmed (grep + tests) |
| "RAG-grounded report writer" (line 121) | Retrieval is optional; the reporter prompt already holds all raw tool output. A report was produced and saved with zero retrievals. | Confirmed (`t17_checks.py`) |
| `cp .env.example .env` (line 72) | `.env.example` is deleted in the working tree (uncommitted). | Confirmed (`git status`) |
| `EMBEDDING_MODEL`, `CHROMA_PERSIST_DIR` | Not documented in the README. | Confirmed (grep) |
The standalone MCP server claim is true: it works with a real MCP client over stdio.
- Fix: either use `fastmcp.Client` (the spike shows a sync bridge that works) or rename and describe these as direct calls; delete the SSE claim.

## C-14: Embedding configuration handling
- Severity: **Low**. Confirmed (`t12_embedcfg.py`).
- `config/llm.py:118` UI runs ignore `EMBEDDING_MODEL`: CLI uses `...-3-large`, UI uses `...-3-small`, so they silently use different knowledge bases.
- `:141` `EMBEDDING_MODEL` is ignored unless `LLM_PROVIDER` is set.
- `:247-252` collection names collide after 63-char truncation (`paraphrase-multilingual-mpnet-base-v2` vs `...-MiniLM-L12-v2` under `sentence-transformers/`) and after punctuation folding (`model-1.5` vs `model-1-5`).
- A vector size change in an existing collection makes ingest and query fail (`Collection expecting embedding with dimension of 64, got 32`) until the directory is deleted by hand.
- Anthropic path: local MiniLM must be downloaded on first use; with no egress the ingest fails (`ConnectError`), after research has been done. The cache on this machine holds only an unextracted 17 MB archive. A successful local embedding run is **Not Tested** (download not performed).
- Fix: one code path for CLI and UI; hash suffix in collection names; preflight the embedding model before research.

## C-15: Chroma durability and multi-process behaviour
- Severity: **Low** (needs disk damage or CLI and UI used together). Confirmed.
- Truncated or garbage `chroma.sqlite3`: every run fails (`database disk image is malformed` / `file is not a database`); no detection or rebuild, although the store is only a cache.
- Truncated HNSW `.bin` files: `InternalError ... hnsw segment writer`, then `malloc_consolidate(): invalid chunk size`, process **dumped core** (seen once). That would take down the Streamlit server.
- Two processes: a long-running process did not see another process's write in similarity search (3/3), although `count()` included it.
- Fine: `kill -9` during ingestion, store reopened 5/5; 3 concurrent writer processes, no errors and all 451 rows counted.
- Fix: on open failure move the directory aside and recreate; document single-process use or run a Chroma server.

## C-16: MCP server and wrapper error handling
- Severity: **Low**. Confirmed (`t07_mcp.py`, `t10_wrappers.py`).
- `research_mcp_server.py:65,82`: parsing is outside `try`. HTML or truncated body, or an empty `<title/>`, raise (`mismatched tag`, `'NoneType' object has no attribute 'strip'`). The server survives and returns `isError=true`.
- HTTP failures are returned as successful results (`isError=False`, `{"error": "HTTP Error 503..."}`).
- `:48` `max_results` has no lower bound (-1 is forwarded; real arXiv answers 400). No query length cap (200k chars sent, 414 from the test proxy). An empty query is forwarded.
- An arXiv error entry is returned as a paper titled "Error" (simulated feed).
- No `minimum`/`maximum`/`maxLength` in the tool schema.
- Brave (`mcp_client.py:163-190`): no result size cap (2 MB snippet passed straight to the LLM); `{"web": null}` surfaces as `'NoneType' object has no attribute 'get'`. Errors are caught.
- Info: at startup the FastMCP server checks PyPI for updates (the spike printed "Update available: 4.2.12"); set `FASTMCP_CHECK_FOR_UPDATES=off`.

## C-17: Citation formatter output
- Severity: **Low**. Confirmed.
- `research_mcp_server.py:110-134`: `["Plato"]` gives `Plato, . (2026)`; `["Doe, John"]` gives `John, D.`; "Martin King Jr." gives `Jr., M. K.`; `[""]` raises `list index out of range`; more than 6 authors gives "... et al." and no `&` (not APA 7, despite the claim).
- Through the LangChain wrapper, which skips schema validation, `authors="John Doe"` gives `J, o, h, n,  , D, ... et al.` with no error (the real MCP server rejects it).
- The arXiv tool returns `published` but the formatter requires `year`; passing an arXiv record through fails (`unexpected keyword argument 'published'`).
- Fix: validate in the function (list type, non-empty names), handle single names and suffixes, accept arXiv records.

## C-18: `output/` directory
- Severity: **Low**. Confirmed (`t06_output.py`).
- Same topic in the same second overwrites (`content: report by user B`); topics sharing the first 40 characters share a name.
- Non-atomic write: a lone surrogate leaves a 0-byte file and raises.
- `main.py:144`: CLI prints "Report also saved to ./output/ directory" even when nothing was saved (`output/ exists: False`).
- Never cleaned; relative to the current directory (as is `chroma_db`), while history is relative to the script (code reading).
- Fix: unique suffix, `open(..., "x")`, save deterministically in code rather than by LLM choice.

## C-19: Tool registration
- Severity: **Low**. Confirmed (`t11_tavily.py`).
- The researcher prompt names `tavily_search_results` (`research_graph.py:213`); the registered tool is `tavily_search`.
- `brave_search_remote_mcp` is bound even without `BRAVE_API_KEY`, so the model can waste turns on a tool that only returns "not set".

## Info
- History growth: 50 chats x 20 undo versions of a 32 KB report = 33.6 MB, rewritten in full on each edit (253 ms save, 125 ms load). File mode 0664.
- `MAX_RAG_CHUNKS=0` raises `TypeError` in retrieval; `MAX_RAG_CHUNKS=abc` crashes at import.

## Checked and fine
- MCP stdio handshake, tool and resource listing, `info://server`; schemas have correct types, required fields and `additionalProperties: false`; wrong, missing and extra arguments are rejected with clear errors; server stays usable after errors; unicode handled; query is URL-encoded (no parameter injection); stdout stays clean (stderr carries diagnostics).
- `stdio_client_spike.py` runs: discovery, sync call, worker-thread call.
- README smoke command `tools[0].run('LangGraph')` works.
- A UI-typed key was not found in any persisted file (history, Chroma).
- Disk-full during history save keeps the original file (leaves a partial `history.tmp`).
- Empty and whitespace ingestion is a no-op; empty, unicode and 1 MB retrieval queries did not fail with the fake embedder (a real provider would reject 1 MB: Not tested).

## Not tested / blocked
- Real embedding providers, their rate and size limits; real Tavily and Brave (no keys, no paid calls); Tavily was only checked for its unreachable-API behaviour (returns an error dict, does not raise).
- Successful local (Anthropic path) embeddings: needs a model download.
- Claude Desktop integration (not available).
- Power-loss durability, multi-host deployment, retrieval quality with real embeddings.
