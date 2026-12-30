"""Every research tool fails: is a report still produced and presented as success?"""
import tempfile, urllib.request
from unittest import mock
from common import *
from config import settings
from agents.research_graph import run_research
settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_")
real = urllib.request.urlopen
def no_arxiv(u, *a, **k):
    if "arxiv" in str(getattr(u, "full_url", u)): raise OSError("arxiv unreachable (simulated)")
    return real(u, *a, **k)
script({"researcher": [{"tool_calls": [{"name": "web_scraper", "args": {"url": "http://127.0.0.1:1/a"}},
        {"name": "arxiv_search_mcp", "args": {"query": "x"}}, {"name": "brave_search_remote_mcp", "args": {"query": "x"}}]}],
    "reporter": [{"content": "# Report\n\n## References\n- https://made-up.example/paper"}]})
ev = []
with mock.patch("urllib.request.urlopen", side_effect=no_arxiv):
    s = run_research("solar", status_callback=ev.append)
print("report:", repr(s["report"]), "| last event:", ev[-1])
print("tool results:", [m.content[:50] for m in s["messages"] if m.type == "tool"])
print("events mentioning failure:", [e["message"][:60] for e in ev if "error" in e["message"].lower() or "fail" in e["message"].lower()])
