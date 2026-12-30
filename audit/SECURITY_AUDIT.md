# Security Audit

Loopback-only testing with fake keys. Full evidence and reproductions: `evidence/A/REPORT.md`. Severities: `FINAL_AUDIT_REPORT.md`.

## Attack scenarios

| Scenario | Result | Findings |
|---|---|---|
| Someone on the network opens the app | Uses the owner's keys, reads and deletes all chats | F-01 |
| User or injected page asks for an internal URL | Internal content returned to the model and sent to the provider | F-16 |
| Hostile web page injects instructions | Text reaches a tool-holding model; whether a real model obeys is **not tested** | F-17 |
| Model supplies `../` as a topic | Markdown file written outside `output/` (suffix and length limit overwrite risk) | F-07 |
| Model or page text contains a remote image | Viewer's browser calls the outside host with no click | F-18 |
| Second user runs research | First user's key, content and progress can reach them | F-02, F-03, F-04 |
| Malicious site, devcontainer flags | Forged-origin websocket accepted; real browser delivery **not tested** | F-19 |
| Operator sets `LANGSMITH_*` | Content leaves the machine while the log says tracing is off | F-21 |
| Huge or slow page | Memory spike, held request | F-20 |

## Checked with no problem found

- No script execution from report, activity log or topic (script tags, event handlers, iframes, `javascript:` links).
- `file://` URLs refused; no tool reads local files.
- Git history on all branches: no secrets by pattern scan. Values were not compared with the real `.env`.
- UI-typed key absent from history, logs and trace payloads. Note F-02: it stays in process memory and is reused.
- Provider base URLs are fixed, so a UI user cannot redirect the operator's key to another host.
- Vendored `.agents` skill: nothing malicious seen in what was read.

## Supply chain

No lockfile (F-40). `pip-audit` reported advisories in chromadb 1.5.9, fastmcp 3.2.4, orjson 3.13.0 and pillow 13.0.0 (F-41). The chromadb ones concern its server, which this app does not start. No exploit was attempted and the validator did not re-run the scan.

## Not applicable

JWT, password, session, CSRF-on-forms, SQL and NoSQL injection, role and tenant checks: the app has no accounts, forms API or database server.

## Local housekeeping

`.env` is group and world readable by mode (0664). The home directory currently blocks other users; `chmod 600 .env` is still advisable.
