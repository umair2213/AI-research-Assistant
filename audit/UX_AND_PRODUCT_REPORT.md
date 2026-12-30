# UX and Product Report

Simulated user journeys, not research with real users. Evidence and screenshots list: `evidence/D/REPORT.md`.

## Journeys

| Journey | Outcome |
|---|---|
| First visit, desktop | Clear: suggestions and one input box |
| First visit, phone | Sidebar covers the page (F-33) |
| Wait for a report | Stepper helps; log stays at the oldest line (F-32); retries are invisible for 25 to 32 s (F-11) |
| Something goes wrong | Raw provider text, no advice, topic must be retyped |
| Edit the report | Natural, but a stray click loses the edit (F-29) |
| Come back after refresh | Page is empty; the chat is in the sidebar only if the run had finished |
| Start a new topic | Must know to press "New chat"; the same box otherwise edits |

## Product questions

- **Does it solve the problem?** Partly. It produces a report, but sources are not traceable (URLs are lost) and academic search is off-topic, which matters most for a research tool.
- **Is user data handled transparently?** No. Content goes to the LLM provider and optionally LangSmith with no notice; "Delete all" leaves data on disk.
- **Are important actions reversible?** Edits yes (undo). Deletion no.
- **Is it predictable?** Not when two tabs are open or a run is interrupted.

## Claims versus implementation

| README says | Actual |
|---|---|
| Production-grade | No tests, access control, timeouts or deployment definition |
| Remote MCP server over HTTP/SSE | Plain REST call to Brave |
| Connects to local MCP server | Imports the file and calls functions |
| RAG-grounded report writer | Retrieval is optional and mixes runs |
| Supervisor routes the workflow | Routing is fixed; the call's output is ignored |

## Accessibility

Small text contrast is 2.47 to 3.58:1 (below 4.5:1); progress is not announced to screen readers. Keyboard access and visible focus work. No screen reader test was done.

## Suggested product priorities

Keep the user's work safe, show sources per claim, add cancel and retry, confirm deletion.
