# Agent Team Plan

The application is small (about 2,000 lines of application Python plus CSS), has no database server, no HTTP API of its own and no authentication system. A 12-13 agent team would mostly duplicate work, so the pool of roles is merged into a lead plus six specialists.

| ID | Agent | Merged roles | Owns | Output |
|---|---|---|---|---|
| L | Lead Architect (main session) | Audit manager, product manager | Plan, tracker, consolidation, all files in `audit/` | Final reports |
| A | Security and privacy | Security, penetration testing, supply chain | `tools/`, secrets, logging, git history, dependencies, UI injection | Security findings |
| B | Orchestration, AI reliability and failure policy | AI/ML, backend | `agents/`, `config/llm.py`, `config/settings.py`, loops, retries, fallback | AI and failure findings |
| C | Data, RAG and integrations | Database, backend/API, MCP | `rag/`, `mcp_server/`, persistence, tool contracts | Data findings |
| D | Functional QA and UX | QA, frontend, end user, accessibility | `main.py` UI and CLI workflows in a real browser | Functional and UX findings |
| E | Performance, operations and code quality | Performance, DevOps/SRE, maintainability | Resources, concurrency cost, deployment, lint, docs drift | Performance and quality findings |
| V | Independent validator | Validation and regression | Re-running reproductions from A-E, challenging severity | Verdict per finding |

## Execution

- A to E run in parallel. V runs after them.
- Overlap rule: the agent that owns the file reports the root cause; others mention it only if their impact differs.

## Coordination rules given to every agent

- Work only in a private copy of the application in the session scratchpad. Never modify the real project.
- Never open the real `.env`. Use fake credentials and the shared fake LLM server. No paid API calls, no LangSmith traces.
- No attacks on third-party systems. Network-abuse tests use loopback canaries started by the agent.
- Stop only processes you started, by PID.
- Every finding needs a reproduction and its observed output. Label anything not executed as Not Tested or Blocked.
