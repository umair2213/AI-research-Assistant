# Baseline State (before remediation, 2026-12-29)

- Branch `new` at `10af84d`, with uncommitted user work: `agents/research_graph.py` and `main.py` modified, `.env.example` deleted; `audit/` untracked.
- Backup made outside the repository: `../AI-research-Assistant-backup-20261229/` (patch of uncommitted changes and a working-tree archive; `.env` excluded).
- Work branch `remediation` created from that state; the uncommitted changes are carried along unchanged. Nothing is committed.
- `audit/tests`: 8 passed, 15 expected failures (known defects). No other tests exist.
- Pre-existing runtime problem: all 4 research runs in `logs/app.log` ended in `OpenAIRateLimitError`.
- Not available: live LLM, Tavily, Brave and LangSmith test credentials. The real `.env` is not read or used.
- The `.env.example` deletion is left as the user made it; new settings are documented in the README and `remediation/NEW_SETTINGS.env.example`.
