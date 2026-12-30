# Shared brief for audit specialists

The user asked for an evidence-based pre-production audit (audit only: no code fixes) of a small Python app:
a LangGraph research agent with a Streamlit UI and CLI.

Read first: /home/hasnain/Desktop/research_clone/AI-research-Assistant/audit/PROJECT_UNDERSTANDING.md

## Paths
S=/tmp/claude-1000/s/196745769850/scratchpad
- Real project (READ ONLY, never write there): /home/hasnain/Desktop/research_clone/AI-research-Assistant
- Clean copy of the code without secrets: $S/base
- Your private workspace: $S/agents/<your-letter>/  (start with: cp -r $S/base $S/agents/<letter>/app)
- Shared venv: $S/venv  (pytest, ruff, mypy, bandit, pip-audit, vulture, radon, playwright installed; do not pip install
  into it. If you need another package, make your own venv under your workspace.)
- Harness: $S/harness  (source env.sh; fake_llm.py = loopback fake OpenAI chat+embeddings API with scriptable
  tool calls / errors / delays; patch_llm.py points the app at it; run_app.py runs the Streamlit UI against it.)
  A smoke run of the whole pipeline with these works.

## Hard rules
- NEVER read, print or copy the real project's .env file: it holds live keys. Use only the fake values in env.sh.
- No paid API calls, no LangSmith tracing (env.sh turns it off).
- No attacks on third parties. Network-abuse tests use loopback servers you start yourself. A few ordinary requests
  to public services (arXiv, Wikipedia) with generic queries are acceptable where needed; send no user or project data.
- Do not modify anything in the real project, and do not run any git command that changes state.
- Stop only processes you started, by PID. Never pkill/killall by name: other agents are running in parallel.
- Use only your assigned ports.
- Run python with your private app copy as cwd.

## Reporting
A finding is "Confirmed" only if you executed a reproduction and saw the result. Otherwise label it
"Code-reading only" or "Not tested". Do not inflate severity. Severity: Critical / High / Medium / Low / Info, stated
for two deployment assumptions when it differs: (local) single trusted user on localhost, (shared) UI reachable by others.
Also list things you checked that turned out fine, and what you could not test and why.

Write your report to $S/agents/<letter>/REPORT.md. Per finding: ID (<letter>-01..), title, category, severity,
confidence, file:line, expected, actual, reproduction steps, evidence (trimmed real output), root cause, impact,
recommended fix, validation test. Keep reproduction scripts in your workspace so another person can re-run them.
Never put real secret values in a report. Keep your final message short: a table of findings (id, severity, one line,
status) plus anything blocked. The details belong in REPORT.md.
