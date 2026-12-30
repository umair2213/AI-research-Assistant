# Specialist A: security and privacy

Date: 2026-12-29. Code under test: private copy `agents/A/app` (byte-identical to the real project's Python files at test time).
No real keys, no paid calls. The LLM was a loopback fake, so **whether a real model obeys injected text was NOT tested**;
what was tested is what the application does when the model asks for something. No project files were changed.

## How to re-run

```
A=/tmp/claude-1000/s/196745769850/scratchpad/agents/A; cd $A; source ../../harness/env.sh
$VENV/bin/python fake_llm_auth.py --port 8731 &      # harness fake_llm + Authorization capture + "echo" option
$VENV/bin/python canary.py 8632 &                    # "internal service" / attacker host
# scripts: t_ssrf.py t_save.py t_size.py t_multi.py t_redact.py t_cli.py t_logs.py t_clear.py  (run with $VENV/bin/python)
# t_ls.py: bash run_ls.sh   (starts ls_capture.py on 8634)
# t_xss.py / t_side.py / t_ws.py 8631 [--drive]: need the UI first:
(cd app && APP_DIR=$PWD FAKE_LLM_URL=http://127.0.0.1:8731/v1 $VENV/bin/streamlit run $HARNESS/run_app.py \
   --server.headless true --server.address 127.0.0.1 --server.port 8631 --browser.gatherUsageStats false)
```
`t_ws.py` and `t_side.py` overwrite `app/sessions/history.json` or need it seeded (see finding A-09/A-06).

---

## A-01 No access control, and the UI listens on all interfaces by default
- Category: authentication / exposure. Severity: **Critical (shared)**, **Medium (local, on an untrusted LAN)**. Confidence: Confirmed.
- Where: `main.py:590` onward (no gate); no `server.address` in `.streamlit/config.toml`; `config/llm.py:116-117`.
- Expected: loopback by default, or an access gate. Actual: `*:8631` when started without `--server.address`; anyone who connects can run research on the operator's `.env` keys with any model ID they type, read every saved chat, and delete them all.
- Evidence: inside an isolated network namespace (`netns.sh` via `unshare -rn`): `LISTEN *:8631 users:(("streamlit",...))`; `streamlit config show` has `# address =`. A scripted client clicked a saved chat (report text received), clicked "Delete all chats" (`history.json` -> `[]`) and submitted a topic (3 LLM calls on the operator key) (`t_ws_default.out`).
- Root cause: no authentication, per-user scoping or bind setting.
- Impact: cost abuse, disclosure and destruction of research history; multiplies A-02.
- Fix: set `server.address = "127.0.0.1"` in committed config (`.streamlit/` is currently git-ignored, so it would not ship: un-ignore `config.toml`). For shared use, put an authenticating proxy or `st.login` in front, scope data per user, allow-list models, add rate/cost limits.
- Validation: `ss -ltn` shows 127.0.0.1 only; unauthenticated requests are refused.

## A-02 Full-read SSRF through `web_scraper` (agent and report editor)
- Category: SSRF. Severity: **High (shared)**, **Medium (local)** because indirect injection can drive it. Confidence: Confirmed.
- Where: `tools/custom_tools.py:68` (`requests.get(url)`, no validation, redirects followed); `agents/report_editor.py:119-138` (every http link in the chat box).
- Expected: only public http(s) destinations; private, loopback and link-local refused, including after redirects. Actual: all reachable.
- Evidence (`t_ssrf.out`):
  ```
  T1 direct loopback: True
  T2 redirect to internal followed: True
  T3 localhost name / decimal ip / [::ffff] : [True, True, True]
  T5 editor links: [('http://127.0.0.1:8632/internal-admin?via=editor', True)] | internal page sent to LLM provider: True
  ```
  `file://` is refused (no adapter), so this tool cannot read local files such as `.env`. Cloud metadata address not probed.
- Root cause: URL is passed straight to requests.
- Impact: a UI visitor pastes an internal URL and gets the content written into the report; the content also goes to the third-party LLM provider.
- Fix: scheme allow-list; resolve the host and reject non-global addresses; connect to the validated IP (avoid DNS rebinding); handle redirects manually and re-check each hop; optional egress proxy.
- Validation: T1-T3 and T5 must all fail; public URLs still work.

## A-03 Indirect prompt injection has nothing between web content and side-effect tools
- Category: prompt injection / excessive agency. Severity: **High (shared)**, **Medium (local)**. Confidence: Confirmed for the mechanics; model susceptibility Not tested.
- Where: `agents/research_graph.py:448` (researcher has every tool, including `save_report`, `web_scraper`, `rag_retriever`); `agents/report_editor.py:131-138` (page text joined into the same user message as the instruction with `##` headings); `tools/custom_tools.py:71-77` (CSS-hidden text is kept).
- Expected: fetched text marked as untrusted data, side-effect tools constrained, hidden text dropped. Actual: raw page text, hidden `display:none` text included, reaches the model; a page can reproduce the editor's `## Instruction` heading; tool calls execute without checks.
- Evidence:
  ```
  T6 canary hits: [..., '/inject', '/steal?d=data-chosen-by-llm']
  T7 fetched page reaches model raw, incl. hidden text: True | spoofed '## Instruction' intact: True
  T8 editor: messages=2, '## Instruction' headings in user message=2 (1 real, 1 from web page)
  ```
- What injected content can make the app do (each mechanism confirmed separately, not as one live-model chain): fetch any URL and carry data in the query string (A-02); create `.md` files outside the project (A-04); pull other sessions' indexed content with `rag_retriever` (A-08) and leak it; put tracking images and phishing links in the report, log or chat (A-06); crash the run with a `/` in the save topic (A-05). In the edit flow there are no tools, but the whole returned report replaces the current one without a diff (Undo exists).
- Fix: delimit and label untrusted content and tell the model not to follow it (mitigation only); remove `save_report` and `web_scraper` from roles that do not need them; restrict fetches to URLs that came from search results or the user; strip hidden elements; confirm sensitive actions.
- Validation: an injection test set run against the real model, plus deterministic checks that disallowed tool calls are refused.

## A-04 Path traversal in `save_report`
- Category: path traversal. Severity: **Medium (both)**. Confidence: Confirmed.
- Where: `tools/custom_tools.py:142-145`.
- Expected: file always inside `./output`. Actual: the LLM-chosen `topic` may contain `../`.
- Evidence (`t_save.out`):
  ```
  P1 written outside ./output and outside the app dir: ['escaped_20261229_194619.md']
  P2 planted in another dir: ['home_sim/.claude/commands/x_20261229_194620.md']
  ```
- Limits: suffix is always `_<timestamp>.md`, the path is lower-cased, truncated to 40 characters and the target directory must exist, so overwriting a chosen existing file is not practical.
- Impact: attacker-controlled Markdown can be planted anywhere writable, including folders that other tools read as instructions.
- Fix: slugify to `[a-z0-9_-]`, then verify `resolve().is_relative_to(output_dir)`.
- Validation: `../../x`, `a/b`, NUL all produce a file inside `output/`.

## A-05 A `/` (or NUL) in the save topic aborts the whole research run
- Category: input handling / reliability (found while testing A-04). Severity: **Medium (both)**. Confidence: Confirmed.
- Where: `tools/custom_tools.py:143-147`; `agents/research_graph.py:451` (`ToolNode` does not turn this exception into a tool message).
- Reproduce: `t_save.py`. Evidence: `'CI/CD pipelines' -> whole run raised FileNotFoundError`; `'TCP/IP basics'` same; `'bad\x00name' -> ValueError`.
- Impact: an ordinary topic such as "CI/CD" can lose a complete paid run after the report was written, if the model passes the topic as-is.
- Fix: sanitise as in A-04; catch I/O errors inside the tool and return them as text.
- Validation: the three topics complete.

## A-06 Untrusted Markdown in report, activity log, chat and sidebar is rendered: auto-loaded images and links
- Category: output handling / data exfiltration. Severity: **Medium (both)**. Confidence: Confirmed in headless Chromium.
- Where: `main.py:983` (report), `main.py:1030` (chat), `main.py:514-523,890-893,933-935` (log), `main.py:679-680` (sidebar labels).
- Expected: remote images blocked; model text in the log shown literally. Actual: browser fetches them automatically.
- Detail: the log escapes HTML, but the string is still parsed as Markdown; a blank line ends the `<div>` block, so `![..](..)` and `[..](..)` in a model "thought" become a live image and link.
- Evidence (`t_xss.out`, `t_side.out`):
  ```
  canary hits: /px_log, /px_report?d=text-from-the-report, /px_summary?d=chat  (Referer http://127.0.0.1:8631/)
  activity log anchors: [['Session expired - sign in again', 'http://127.0.0.1:8632/phish']]
  fresh visitor's browser hit attacker URL from another session's saved-chat label: True
  ```
- Impact: injected content can send report text (or anything in model context) to an outside host with no click, and track or phish other viewers.
- **Held:** no script execution: `<script>`, `onerror`, `<iframe>`, `javascript:` links, and HTML in the topic were all inert (`script execution flags: [None, None, None, None, None]`; `javascript:` href became `#`). A `data:text/html` href survives (browsers block top-level navigation to it; not clicked).
- Fix: strip or proxy remote images before rendering; `html.escape` alone is not enough for the log, render it with `st.text`/`components` or also escape Markdown and newlines.
- Validation: canary receives zero requests on render.

## A-07 One user's typed API key is reused for other users' embeddings
- Category: secret handling. Severity: **High (shared)**, **Low (local**: after changing the key, the old one keeps being used for embeddings until restart). Confidence: Confirmed.
- Where: `rag/retriever.py:36-49` (module-global cache keyed only by provider+model; the embedding client with the first caller's key is cached).
- Expected: each run uses only its own key; the UI caption says the key "is kept in this browser session only" (`main.py:748`). Actual: it stays in the server process and is used for later sessions.
- Evidence (`t_multi.out`; A and B ran with different UI keys):
  ```
  K1 user B run: chat requests authorised with key of -> ['B', 'B', 'B', 'B']
  K1 user B run: embeddings requests authorised with key of -> ['A']
  ```
- Impact: user A pays for B; B with an invalid key still gets embeddings; if A's key is revoked, everyone's RAG fails until restart. The same applies from an operator `.env` key to UI-key users.
- Fix: do not cache clients that hold credentials; build the `Chroma` wrapper per run (cache only the persistent client).
- Validation: rerun `t_multi.py`; B's embedding requests show B.

## A-08 The vector store is shared by all runs and users, forever
- Category: privacy / persistent injection. Severity: **High (shared)**, **Low (local)**. Confidence: Confirmed.
- Where: `rag/retriever.py:36-49,117` (no per-run filter); `agents/research_graph.py:282-284` (source tag is the tool name, not the URL).
- Evidence: `R1 user A's scraped page reaches user B's model via rag_retriever: True | source tag: ['web_scraper']`.
- Impact: one user's research content (and any poisoned page) enters later users' and later topics' reports; the lost URL also means it cannot be traced or removed by source.
- Fix: one collection or a metadata filter per run/session, delete after the run or with the chat; store the URL as source.
- Validation: second run retrieves only its own chunks.

## A-09 Progress events cross between concurrent sessions
- Category: privacy / isolation. Severity: **High (shared)**, not applicable to a single-tab local user. Confidence: Confirmed. (Probably overlaps the reliability specialist's findings; merge.)
- Where: `agents/research_graph.py:42,506-524` (module-global `_status_callback`).
- Evidence: `C1 session A: 2 events ... node events: []` / `session B: 20 events, events mentioning the other session's topic: 2; node events: ['supervisor','supervisor','researcher',...]`.
- Impact: B's screen (and B's saved log in the shared history) shows A's topic, model output and tool arguments; A's UI goes silent.
- Fix: pass the callback through state/config or a `ContextVar`.
- Validation: each callback receives only its own events.

## A-10 Cross-origin control of the UI: devcontainer disables protection; defaults accept a rebound hostname
- Category: CSWSH / DNS rebinding. Severity: **High (devcontainer flags)**, **Medium (default config, local or LAN)**. Confidence: Confirmed server-side with a non-browser client sending forged Origin/Host; **delivery from a real browser NOT tested** (browser local-network-access restrictions and Codespaces' authenticated port forwarding can block it).
- Where: `.devcontainer/devcontainer.json:22` (`--server.enableCORS false --server.enableXsrfProtection false`); no `server.allowedHosts`.
- Evidence (`t_ws_devcontainer.out`, `t_ws_default.out`):
  ```
  devcontainer flags: Origin http://evil.example -> ACCEPTED; clicked saved chat -> report received True;
                      Delete all chats -> history []; LLM calls on operator key: 3
  default config:     Origin http://evil.example -> REFUSED (403)
                      Host+Origin rebind.example:8631 -> ACCEPTED, same read/delete/run actions
  ```
- Impact: a web page visited by the user could read and delete chats and spend credits.
- Fix: remove the two flags; set `server.allowedHosts = ["localhost","127.0.0.1", <real host>]`.
- Validation: `t_ws.py` refused in both cases.

## A-11 Fetching has no size cap, total deadline or content-type check
- Category: resource exhaustion. Severity: **Medium (shared)**, **Low (local)**. Confidence: Confirmed.
- Where: `tools/custom_tools.py:68-80` (download and parse everything, then truncate to 8000).
- Evidence (`t_size.out`): 200 MB body -> peak RSS 289 -> 939 MB for 8000 characters returned; a 1-byte-per-2-s response held the call 60 s despite `timeout=10` (per read, not total).
- Impact: a few large or slow links can exhaust memory or stall runs indefinitely.
- Fix: `stream=True`, byte cap (for example 2 MB), monotonic deadline, accept text/HTML only.
- Validation: rerun `t_size.py`.

## A-12 LangSmith tracing can be active while the app logs "tracing disabled"
- Category: privacy / data flow. Severity: **Medium (both)** (needs the operator to have set LangSmith variables). Confidence: Confirmed against a loopback LangSmith endpoint.
- Where: `main.py:35-45` only checks `LANGCHAIN_*`; the SDK also honours `LANGSMITH_TRACING`/`LANGSMITH_API_KEY`.
- Reproduce: `bash run_ls.sh`. Evidence (mode A, only `LANGSMITH_*` set): log `langsmith tracing disabled (...)`, yet `captured bytes=97147` containing the topic, fetched internal page text, draft report, edit instruction and final report. Mode B (`LANGCHAIN_*`) sends the same and logs "enabled".
- **Held:** neither the UI-typed key nor the provider key appeared in the payload.
- Impact: all research content leaves the machine while the operator is told it does not; the UI shows no notice to users in either mode. The `_ls_client` created in `main.py:41` is never used.
- Fix: derive the log line from `langsmith.utils.tracing_is_enabled()`; disclose tracing in the UI; consider input/output masking; document in README.
- Validation: log matches traffic in all variable combinations.

## A-13 Redaction logger: the core holds, the broader guarantee does not
- Category: logging. Severity: **Low (both)**. Confidence: Confirmed (`t_redact.out`, `t_logs.out`).
- Where: `config/logging_setup.py:59-74,100-110`; `_tool_names` at `agents/research_graph.py`.
- Held: env-secret literals, UI-typed key, `sk-`/`AIza`/`lsv2_` shapes, `/home` paths, tracebacks dropped by the app's handlers. A full run at INFO and DEBUG wrote no key, topic, report, thought or tool argument.
- Leaks through `redact()`: `{"api_key": "..."}` and `{'X-Subscription-Token': '...'}` (quoted key names; matters only for keys not registered as literals); `user:password@host` URLs; full URLs with ordinary query parameters; paths under `/workspaces`, `/app`, `/usr`; path segments after a space. At `LOG_LEVEL=DEBUG` a failed fetch logs the URL path (`url: /URL-CANARY...`), contrary to "Never: full URLs".
- Log forging: a tool name containing a newline (LLM-controlled) produced a convincing second line `... | ERROR | app.auth | ... | FORGED LINE`.
- Fix: escape CR/LF in the filter; allow only known tool names in the log; extend patterns (URLs -> scheme://host, userinfo, quoted keys, any absolute path).
- Validation: `t_redact.py` prints `held` for every row.

## A-14 CLI prints an unredacted traceback after the redacted message
- Category: secret/path exposure. Severity: **Low (both)**. Confidence: Confirmed.
- Where: `main.py:121-125` (`raise`).
- Evidence (`t_cli.err`, fake provider echoing a key-like string): console line shows `<api-key>`, then the traceback ends `OpenAIAuthenticationError: Error code: 401 - rejected key sk-or-v1-LEAKEDCANARY...`, with absolute paths.
- Note: real providers usually mask keys in errors; the reliable exposure is paths and any echoed request content, which matters if stderr is collected.
- Fix: `sys.exit(1)` instead of `raise` (full trace only behind a debug flag).

## A-15 "Delete all chats" leaves the research content on disk; no retention
- Category: privacy / retention. Severity: **Medium (shared)**, **Low (local)**. Confidence: Confirmed for Chroma content persisting and by code for the delete handler (no deletion call exists anywhere in the app: grep for `delete_collection|.delete(|unlink|os.remove|rmtree` returns nothing).
- Where: `main.py:692-696`.
- Evidence: canary page text present in `chroma_db/chroma.sqlite3` (4 matching lines); only `history.json` is emptied; `output/*.md` also remain. The history file is created `0664`.
- Fix: delete associated vectors and output files; document retention.

## A-16 Wikipedia and arXiv are queried over plain HTTP
- Category: transport security. Severity: **Low (both)**. Confidence: Confirmed (request URL captured and blocked before sending).
- Where: `mcp_server/research_mcp_server.py:49-53`; `wikipedia` library `API_URL = 'http://en.wikipedia.org/w/api.php'` used via `tools/builtin_tools.py`.
- Impact: queries visible on the network; responses can be altered in transit, an injection entry point (A-03).
- Fix: `https://` for arXiv; `wikipedia.wikipedia.API_URL = "https://..."`.

## A-17 Dependencies are not reproducible; declared floors permit vulnerable versions
- Category: supply chain. Severity: **Medium (shared)**, **Low (local)**. Confidence: Confirmed.
- Where: `requirements.txt` (22 requirements, 1 exact pin `fastmcp==3.2.4`, no lockfile, no hashes); `.devcontainer/devcontainer.json:18` also installs unpinned `streamlit`, image tag floating.
- Evidence: `pip-audit` over the floor versions (`floors.txt`, `--no-deps`) reports about 38 advisory entries across streamlit, langsmith, requests, text-splitters, langgraph, chromadb and others. A fresh install normally resolves newer versions, so this is not the current installed state. `tenacity` is imported but not declared.
- Fix: lockfile with hashes (`uv`/`pip-compile`), raise floors, audit in CI.

## A-18 Known advisories in the installed set (205 packages): 4 packages affected
- Severity: **Low (both)**. Confidence: advisories Confirmed (`pipaudit.json`); reachability is Code-reading only, no exploit attempted.
  | Package | Advisory | Reachable here? |
  |---|---|---|
  | chromadb 1.5.9 | CVE-2026-45829 (critical pre-auth RCE), -45830, -45831, -45833; no fixed version listed | They concern the Chroma HTTP server; the app uses the embedded client and starts no server. Never expose a Chroma server with this version. |
  | fastmcp 3.2.4 | GHSA-7xgj-8392-5q4r (authz skipped with transforms); fixed 3.4.10 / 4.1.2 | Server has no auth or transforms. Upgrade anyway (exact pin holds it back). |
  | orjson 3.13.0 | 4 memory-safety advisories, e.g. CVE-2026-111186; no fix listed | Transitive; whether attacker-shaped data reaches `orjson.dumps` in the vulnerable form was not analysed. Track; consider pinning below 3.12. |
  | pillow 13.0.0 | CVE-2026-137940 (ImageMath crash) | ImageMath not used. |

## A-19 Info
- **Secrets in git: none found.** All 5 commits, all branches and remotes, 611 objects (0 unreachable), plus the working tree excluding `.env*`, scanned by pattern (`scan_history.py`): 0 hits. `.env.example` in history holds only placeholders or empty values. `.env`, `sessions/`, `logs/` were never tracked and are ignored. Limit: pattern-based only; values were not compared with the real `.env` (not read).
- Real `.env` and `logs/app.log` are mode 0664; `/home/hasnain` is 0750, so other local users cannot reach them now. `chmod 600 .env` is still advisable.
- `.agents/skills/no-slop-ui` (24 committed files): read `SKILL.md`, the validator script and workflow, grepped the rest for network/exec/secret patterns and hidden Unicode: nothing malicious seen. It is third-party instruction text for coding agents, so review on update. `computedHash` in `skills-lock.json` was not verified (hashing method unknown). The nested workflow does not run from that location.
- `brag-output/` (125 MB, unrelated to the app): 43 sampled frames show synthetic mock data; text files have no paths, e-mails or keys. Not all 619 images were viewed.
- Streamlit usage statistics are on by default (`browser.gatherUsageStats` not set) (config reading only).
- `.streamlit/` is git-ignored, so security settings placed there would not reach other clones.

## Checked and fine
No script execution from report/log/topic (A-06); `file://` refused; no local-file-read tool; search queries are URL-encoded; MCP server is stdio only; UI key not in logs or LangSmith payload; default Streamlit origin check refuses a plainly foreign Origin; provider base URLs are fixed, so a user cannot redirect the operator key to another host.

## Not tested
- Behaviour of real LLMs under injection; live Tavily, Brave, LangSmith services.
- Browser-side delivery of A-10 and real DNS rebinding; Codespaces port-forwarding behaviour.
- SSRF against a real cloud metadata service.
- Exploitation of the dependency advisories.
