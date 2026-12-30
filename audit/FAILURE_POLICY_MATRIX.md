# Failure Policy Matrix

"Current" behaviour was tested against a fake LLM unless marked. "Policy" is the recommendation.

Categories: **A** critical, **B** recoverable, **C** non-critical, **D** user or input error.

| Failure | Cat | Current behaviour | Policy: retry | Fallback | Continue? | Stop scope | User response |
|---|---|---|---|---|---|---|---|
| Missing API key | A | Fails before any request (CLI adds traceback) | No | No | No | Run | Name the setting |
| Bad env value or unwritable data folder | A | Crash at import, or failure after paid calls | No | No | No | Startup | Clear startup error |
| Authentication boundary absent | A | Anyone can use the app | n/a | No | No | Do not expose | Login required when shared |
| 400, 401, 403, 404, 413, 422 | D | 5 attempts, about 27 s, raw text | No | No | No | Run | Plain message naming the setting |
| 408, 429 | B | 15 attempts; about 10 minutes with `Retry-After: 60` | 2-3, honour `Retry-After` within a deadline | Second model | Yes | Run | "Provider busy", with retry button |
| 5xx, 529, dropped connection | B | 15 attempts | 3 with backoff and jitter | Second model | Yes | Run | Same |
| Provider never answers | B | Waits indefinitely, no cancel | Once, after per-call timeout | Second model | No | Run | Timeout message; cancel |
| 200 with bad body | B | 5 attempts | Once | No | No | Run | Plain message |
| Embedding failure | C | Run fails, research lost | 3 for transient | Report from tool results without RAG | Yes | Feature | Warning |
| LLM failure at report stage | B | Run fails, research lost | As above | Second model; resume from checkpoint | Yes | Run | Keep research, offer retry |
| Wikipedia, arXiv, Brave or scraper returns an error string | C | Model sees it | No | Other sources | Yes | Tool | Show in activity log |
| Tool raises an exception | C | **Run fails** | No | Return error to model | Yes | Tool | Show in activity log |
| Save to disk fails | C | **Run fails** | No | Keep report in memory | Yes | Feature | Warning |
| Every research source fails | B | Report marked complete | No | No | No | Run | "No sources could be read" |
| Unknown tool or invalid arguments | C | Error returned to model | Model | No | Yes | Call | None |
| Malformed tool-call JSON | B | Silently skipped | Model, with error message | No | Yes | Call | None |
| Agent loop does not end | B | Hits recursion limit, all discarded | No | Force final answer at cap | Yes | Agent | "Research was cut short" |
| Empty, truncated or refused answer | B | **Reported as success** | Once | Second model | No | Run | Error or "incomplete" warning |
| Editor output without report tags | D | Rejected, old report kept | Once | No | Yes | Edit | Clear message (current is good) |
| Editor output truncated | B | **Overwrites report** | Once | No | Yes | Edit | Keep old report |
| Link fetch fails | C | Marked per link | No | No | Yes | Link | Warning (current is good) |
| History file corrupt | A (data) | **Overwritten** | No | Back up, start empty | Yes | Feature | Warning naming backup |
| Vector store corrupt (not re-run by validator) | C | Every run fails | No | Move aside and rebuild | Yes | Store | Warning |
| Blocked URL (once F-16 is fixed) | D | n/a | No | No | Yes | Call | Generic refusal; never bypass |

## Cascading failure controls

| Control | Present? |
|---|---|
| Per-call timeout, run deadline | No |
| Retry budget | No (two layers multiply) |
| Circuit breaker | No |
| Concurrency limit or queue | No |
| Load shedding | No |
| Readiness check | No (liveness only, from Streamlit) |

For a single local user, timeouts, one retry layer and loop caps are enough. Circuit breakers and queues become relevant only if the app is shared.
