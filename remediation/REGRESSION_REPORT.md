# Regression Report

## Executed
- `tests/`: 129 passed (3.11.11 and 3.12.3), run from copies without `.env`, after the last code change.
- User journeys in a real browser and CLI (QA 1): research, edit, undo, delete, cancel, refresh, two contexts, sign-in.
- Original audit reproductions re-run against the new code by QA.
- Page text extraction compared with the previous BeautifulSoup output on 13 saved pages: 0-0.4 % of words missing on 10; arXiv 8 %, GitHub 8 %, Streamlit docs 15 %, in content those pages mark hidden.

## Intentional behaviour changes
- The app listens on localhost only.
- The scraper refuses non-public addresses and ignores HTTP proxies.
- The research knowledge base does not persist between runs; `chroma_db/` is left untouched and unused.
- The Tavily tool takes only a query.
- "Delete all" also removes legacy `history.json` and its backups.
- The supervisor model call is gone; reports are saved by the application.

`audit/tests` targets the old interfaces and now fails or passes unexpectedly; it was left unedited. `tests/` replaces it.
