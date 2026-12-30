# Remediation Plan

Nothing here has been implemented. Finding details are in `FINAL_AUDIT_REPORT.md`.

## Step 0: containment (configuration only)

| Action | Finding |
|---|---|
| Set `server.address = "127.0.0.1"` in `.streamlit/config.toml` | F-01 |
| Stop ignoring `.streamlit/config.toml`, so the setting and theme reach clones (keep `secrets.toml` ignored) | F-37 |
| Remove the CORS and XSRF flags from the devcontainer | F-19 |
| Get one live run to succeed (model or quota) | F-48 |
| Decide whether the `.env.example` deletion is intended; restore it if not | F-43 |

## Step 1: stop losing and corrupting results

| Order | Action | Findings | Note |
|---|---|---|---|
| 1 | Slugify filenames; make saving non-fatal; return tool errors to the model; continue without RAG | F-07, F-06 | Do together |
| 2 | Save the report in code, remove `save_report` from the model, validate the final answer | F-12, F-34, F-27 | |
| 3 | Normalise message content to text, then stop sending `temperature` to Anthropic | F-13, F-14 | F-14 alone exposes F-13 |
| 4 | Fix the arXiv query | F-22 | Independent |
| 5 | Reject truncated edits | F-15 | |

## Step 2: separate users and runs (required before sharing)

| Order | Action | Findings |
|---|---|---|
| 1 | Per-run callback | F-03 |
| 2 | Stop caching credentials; lock store creation | F-02, F-23 |
| 3 | Per-run collection; ingest only real sources with URLs | F-04, F-05 |
| 4 | Replace `history.json` with SQLite (scoped per user once users exist) | F-08, F-09, F-31 |
| 5 | Authentication and rate or cost limits | F-01 |

## Step 3: safety of fetched content

URL allow rules and redirect checks (F-16); size and time caps (F-20); strip remote images (F-18); fewer tools per agent role (F-17); honest tracing notice (F-21).

## Step 4: budgets and failure handling

Timeouts (F-10); one retry layer (F-11); per-agent loop caps and history trimming (F-24, F-25, F-26); background jobs with cancel, persisted by the worker (F-28, F-29).

## Step 5: engineering hygiene

Adopt `audit/tests` and add CI (F-42); lockfile (F-40, F-41); startup validation (F-38); split `main.py`; README (F-43); remaining Low items.

## Acceptance for each fix

The listed validation test passes, its `xfail` marker is removed, and someone other than the author re-runs it.
