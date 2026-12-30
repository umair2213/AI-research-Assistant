# Audit Plan and Tracker

## Scope

In scope: all application code, configuration, dependencies, data stores, documentation, and git history (for secrets).

Out of scope or not applicable:

| Item | Reason |
|---|---|
| JWT, sessions, password flows, roles | The application has no authentication |
| SQL schema, migrations, indexes | No relational database |
| Production or third-party attack testing | Not authorized |
| Live model accuracy, cost, real latency | Would require paid use of the operator's keys |
| Code fixes | Not authorized; audit only |

## Method

Static reading, linting and dependency audit; executed tests against a fake OpenAI-compatible LLM in an isolated copy; browser-driven UI tests; loopback-only attack simulation; independent re-run of findings.

## Priority order

1. Exposure of secrets or user data, and file or network abuse through tools.
2. Lost or wrong reports.
3. Hangs, unbounded loops and failure handling.
4. Concurrency and resource growth.
5. UX, maintainability, documentation.

## Severity

Critical, High, Medium, Low, Informational, as defined in the audit brief. Each finding states confidence and deployment assumption.

## Tracker

| Task | Owner | Status |
|---|---|---|
| Phase 1 understanding | L | Done |
| Isolated environment and fake LLM | L | Done |
| Security and privacy | A | Done |
| Orchestration, AI reliability, failure policy | B | Done |
| Data, RAG, integrations | C | Done |
| Functional, UI, UX | D | Done |
| Performance, operations, code quality | E | Done |
| Independent validation | V | Done |
| Consolidated reports | L | Done |

## Outcome

48 findings in the register (47 validated root causes plus 1 from the log). Validator corrections are listed in `evidence/V/REPORT.md`; severities there override the specialists'. False positives: none failed to reproduce. Fixes: none (not authorized). Retesting of fixes: not applicable.

Blocked: live provider, Tavily, Brave and LangSmith tests (no test credentials; the operator's keys were deliberately not used).
