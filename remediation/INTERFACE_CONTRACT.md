# Interface Contract between the three engineers

Follow this exactly. If you must deviate, say so in your final report.

## agents.research_graph (Core provides, App consumes)

```python
run_research(topic: str,
             status_callback: Callable[[dict], None] | None = None,
             llm_config: LLMConfig | None = None,
             cancel_event: threading.Event | None = None) -> dict
```
- Returns a dict with: `report: str` (never empty), `warnings: list[str]` (plain-language, safe to show), `messages`.
- Report is **not** written to disk by the graph. The model has no save tool.
- Events keep today's shape `{type, node, phase?, message, tool?}` with `type` in start, node_start, tool_call, thought, node_done, complete, plus `warning` and `retry`. Nodes are `researcher`, `rag_builder`, `reporter` (no supervisor).
- Raises `config.errors.RunError(user_message)` (and subclasses `QuotaError`, `AuthError`, `RunTimeout`, `RunCancelled`) for every expected failure. `str(exc)` is a short plain message safe for UI and CLI, containing no secrets, paths or provider payloads. `config.llm.MissingKeyError` stays.
- `cancel_event` set => raises `RunCancelled` at the next step.

## agents.report_editor (Core)

`edit_report(report, instruction, llm_config=None, status=None, cancel_event=None) -> {"report", "summary", "links": [(url, ok)], "skipped_links": [url]}`; raises the same errors. Old report is never replaced by partial output.

## tools.custom_tools (Integrations provides, Core and App consume)

```python
save_report_file(content: str, topic: str) -> pathlib.Path
```
- Writes under `<project root>/output/` with a sanitised unique name, never overwrites; raises `OSError` on failure (caller turns it into a warning).
- `get_custom_tools()` returns only `WebScraperTool` and `TextSummarizerTool`. `SaveReportTool` is removed.
- `WebScraperTool()._run(url)` keeps returning text, or a string starting `[WebScraperTool ERROR]`. It never raises.
- Tool error strings from every tool start with `[` and contain `ERROR]`.
- Core's LLM calls inside tools use `config.settings.settings.invoke_llm_with_retry(llm, prompt)` (unchanged name).

## config (Core provides)

- `config.settings.settings`: `LLM_TIMEOUT=90`, `REPORT_TIMEOUT=180`, `WEB_TIMEOUT=20`, `RUN_TIMEOUT=600`, `MAX_RESEARCH_ROUNDS=8`, `MAX_REPORT_ROUNDS=5` (all overridable by env, validated; a bad value logs a warning and uses the default).
- `config.llm.as_text(content) -> str` joins text blocks only.
- Integrations reads `settings.WEB_TIMEOUT` with `getattr(settings, "WEB_TIMEOUT", 20)`.

## storage.history (App, private to App)

SQLite at `<project root>/sessions/history.db`; imports `sessions/history.json` once and keeps that file.

## New environment variables

`APP_PASSWORD` (optional UI password) and those above. Lead documents them.
