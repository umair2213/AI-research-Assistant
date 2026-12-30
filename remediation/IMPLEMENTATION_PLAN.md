# Implementation Plan

The application is about 2,000 lines and most issues share three areas, so the team is split by **file ownership** to prevent overwrites.

```mermaid
flowchart LR
  L[Lead: plan and interface contract] --> B[Core engineer: agents, config, rag]
  L --> A[Integrations engineer: tools, mcp_server]
  L --> C[App engineer: main.py, storage]
  B --> I[Lead: integration, devops, docs, deps]
  A --> I
  C --> I
  I --> Q1[QA 1: functional, browser, regression]
  I --> Q2[QA 2: security, failure and AI behaviour]
  Q1 -->|failures| F[Fix and re-verify]
  Q2 -->|failures| F
```

| Agent | Issues (#) | Owns |
|---|---|---|
| Core | 2, 3, 5, 6, 8, 9, 10, 13 (agent side), 14, 15, 16, 17, 18, 19, 20 (agent side), 21, 22, 24, 34, 38, 40 (redaction), 41 (supervisor) | `agents/`, `config/`, `rag/` |
| Integrations | 4, 7, 12, 13 (hidden text), 14 (tool timeouts), 29, 40 (HTTPS), 41 (MCP, citation, tool names) | `tools/`, `mcp_server/` |
| App | 1, 11, 20 (UI), 23, 25, 26, 27, 28, 30, 32, 36, 37 | `main.py`, `storage/` |
| Lead | 31, 33, 39, 41 (README) | `.gitignore`, `.streamlit/`, `.devcontainer/`, requirements, README |
| QA 1, QA 2 | verification of all | `remediation/qa/`, `tests/` |

Order: the interface contract (`INTERFACE_CONTRACT.md`) first, three engineers in parallel, integration, then independent QA. Engineers do not certify their own work.
