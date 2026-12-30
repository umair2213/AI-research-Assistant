# Solution Review

Original proposals: the audit's fixes and the list agreed with the owner. A = approved, M = approved with modifications, I = needs investigation.

| # | Proposal | Verdict | Final decision and reason |
|---|---|---|---|
| 1 | Bind localhost; password from `.env` | M | Also constant-time comparison and a delay after wrong attempts. This is one shared password, not user accounts: everyone who has it sees all saved chats. |
| 2 | 3 retries then stop (owner's rule) | M | 1 call + 3 retries in a single layer (SDK retries off), honour `Retry-After` up to 30 s, then a quota message. Code cannot create quota. |
| 3 | Errors to model; loop caps; no repeats | A | Caps: researcher 8 rounds, reporter 5, 8 calls per turn, identical call not re-run, tool disabled after 3 failures, then answer without tools. Caps come from the prompt's "5-8 tool calls" and are configurable. |
| 4 | Slugify, stay inside `output/` | A | |
| 5 | Code saves report; remove `save_report` from model; validate, retry once | A | |
| 6 | No temperature for Anthropic | A | Do with 20. |
| 7 | `AND` terms, relevance sort, HTTPS | M | A strict AND of every word can return nothing; drop stop words and fall back to fewer terms. |
| 8 | Do not cache key-bearing client | A | |
| 9 | Per-run callback | A | `ContextVar`, copied into worker threads. |
| 10 | Per-run collection, delete after | M | Use an in-memory Chroma collection per run: no disk, no cross-run data, no cleanup debt. The old `chroma_db/` folder is left untouched; `CHROMA_PERSIST_DIR` becomes unused. The knowledge base no longer persists across runs, which was the defect. |
| 11 | SQLite, import old JSON | A | Keep the JSON file as a backup after import. |
| 12 | Block private addresses, check redirects | M | Also check the address actually connected to (DNS rebinding) and ignore nothing on any hop. |
| 13 | Mark text untrusted, strip hidden text, fewer tools | M | Mitigation only. Prompt injection cannot be fully prevented; residual risk stays. |
| 14 | Timers, return on expiry | M | Python threads cannot be killed, so use network timeouts capped by the remaining run budget, plus deadline checks between steps. Defaults: LLM 90 s, report/edit 180 s, web 20 s, run 600 s. Configurable. |
| 15 | Retry transient only | A | Same code as 2. |
| 16 | Caps, keep work | A | Same code as 3. |
| 17 | Trim history | M | Cap each tool result; reporter gets topic, retrieved passages and source list, not raw history. |
| 18 | Error message back, retry twice | A | |
| 19 | Warn when no sources | A | Warning is written into the report and shown in the UI. |
| 20 | Convert content to text everywhere | A | |
| 21 | Require closing tag and normal finish | A | |
| 22 | Sources only, URL, dedupe | A | |
| 23 | Back up corrupt history | A | Part of 11. |
| 24 | Isolation plus lock | A | |
| 25 | Background job, cancel | M | In-process job registry; job id kept in the page URL so only that tab's link re-attaches. Survives refresh, **not** a server restart. |
| 26 | Disable controls during edit | M | Run edits as background jobs like research. |
| 27 | Confirm; delete everything | M | Delete chat rows and the report files the app recorded for them. Older files in `output/` are not guessed at or removed. |
| 28 | Newest step visible | A | |
| 29 | 2 MB limit | A | Plus total deadline and text content types only. |
| 30 | Remove remote images | A | Keep as ordinary link text. |
| 31 | Re-enable CORS/XSRF | A | |
| 32 | True tracing status, notice | A | |
| 33 | Track `config.toml` | A | Keep `secrets.toml` ignored. |
| 34 | Validate at startup | A | |
| 36 | Form for save; sidebar auto | A | |
| 37 | CLI errors, escape, real path | A | |
| 38 | Balanced parentheses; report skipped links | A | |
| 39 | Lock versions; safe upgrades | M | Generate a lock file and correct minimums; no major upgrades. Some advisories have no fixed version. |
| 40 | HTTPS; better redaction | A | |
| 41 | README, remove supervisor, cleanup | M | Remove only verified unused code; leave `brag-output/` and `.agents/` (owner's files). |
| 35 | Tests and CI | Deferred | Not on the owner's list. Tests are still added to verify fixes; no CI. |

Nothing was rejected. No item is "not reproducible": all were reproduced during the audit except those marked U by the validator (28, 36 mobile part, 37 part, 39, 40, 41), which QA must reproduce on the baseline before accepting.
