import os, sys, io, logging
sys.path.insert(0, "app"); os.environ["TAVILY_API_KEY"]="envsecretvalue-123456"; os.environ["LOG_TO_FILE"]="false"
from config.logging_setup import *
from config.logging_setup import redact, register_secret
setup_logging(); register_secret("sk-or-v1-UITYPED000000000000")
cases = {
 "env secret literal": ("boom envsecretvalue-123456", "envsecretvalue"),
 "UI-typed key": ("boom sk-or-v1-UITYPED000000000000", "UITYPED"),
 "unregistered sk-/AIza/lsv2": ("a sk-proj-abcdefgh12345678 b AIzaSyA1234567890abcdefghij c lsv2_pt_abcdef123456", "abcdef"),
 "JSON-quoted api_key": ('{"api_key": "CANARYopaquekey0001"}', "CANARY"),
 "dict repr header": ("{'X-Subscription-Token': 'CANARYbravekey0002'}", "CANARY"),
 "URL basic-auth": ("GET https://admin:CANARYpw@intra.example/x failed", "CANARY"),
 "full URL w/ user query": ("Retrying ... https://api.example.com/search?q=CANARY-user-query", "CANARY"),
 "path /workspaces (devcontainer)": ("File /workspaces/CANARY-proj/main.py", "CANARY"),
 "path /usr, /app": ("/usr/local/lib/CANARY /app/CANARY", "CANARY"),
 "path /home": ("/home/CANARYuser/x", "CANARY"),
 "path with space": ("/home/u/My CANARY Docs/a.txt", "CANARY"),
}
for k,(text,canary) in cases.items():
    print(f"{'LEAKS ' if canary in redact(text) else 'held  '} {k}")
# log forging through an LLM-chosen tool name
from agents.research_graph import _tool_names
get_logger("graph").info("researcher tool_calls=%d tools=%s", 1, _tool_names([{"name":"x\n2026-01-01 00:00:00 | ERROR   | app.auth | run=- | FORGED LINE"}]))
# traceback suppression
try: raise ValueError("CANARY-exc envsecretvalue-123456")
except Exception: get_logger("t").exception("handled")
