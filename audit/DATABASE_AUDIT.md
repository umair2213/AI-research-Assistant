# Data Store Audit

No relational database: schema, foreign keys, SQL queries and migrations are **not applicable**. The audit covers the files and the vector store. Evidence: `evidence/C/REPORT.md`, `evidence/E/REPORT.md`.

| Area | `sessions/history.json` | `chroma_db/` | `output/` |
|---|---|---|---|
| Isolation | None, one file for all (F-08) | None, one collection per embedding model (F-04) | None |
| Concurrent writes | Lost updates; shared temp file (F-08, F-09) | First-start race (F-23) | Same-second overwrite |
| Corruption | Read as empty then overwritten (F-09) | No recovery, not re-run by validator (F-47) | n/a |
| Integrity | Types not checked on load | Duplicates, errors and model text stored (F-05) | Non-atomic |
| Growth | Capped at 50 chats | Unbounded, about 15.5 MB per 1,000 chunks at 1536 dimensions | Unbounded |
| Deletion | "Delete all" only | Never | Never |
| Backup and restore | None | None | None |

**Measured:** query time stayed between 2.5 and 3.7 ms up to 20,000 chunks. A worst-case 50-chat history is 8 to 34 MB and is rewritten on every change (up to about 250 ms).

**Held:** the vector store reopened after `kill -9` during ingestion (5 of 5); a full disk left the previous history file intact.

**Recommendation:** SQLite for chats (transactions solve F-08 and F-09); a per-run Chroma collection deleted after the report; one data directory resolved from the project root.

**Not tested:** power-loss durability, multi-host use, real embedding dimensions beyond the 1536 growth test.
