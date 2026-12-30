"""Each LangChain wrapper: normal / empty / malformed / unicode / oversized input."""
import json, time, os, logging
logging.disable(logging.CRITICAL)
import common
common.load_app()
import httpx
from config import settings
from mcp_server import mcp_client as mc

def show(label, fn):
    try:
        r = fn(); r = str(r)
        print(f"- {label}: {r[:170]!r}" + (f" …({len(r)} chars)" if len(r) > 170 else ""))
    except Exception as e:
        print(f"- {label}: RAISED {type(e).__name__}: {str(e)[:170]}")

common.reset()
arx, cit = mc.get_local_mcp_tools()
print("arxiv_search_mcp args:", arx.args, "\nformat_citation_mcp args:", cit.args)
show("normal", lambda: arx.invoke({"query": "owls"}))
show("empty", lambda: arx.invoke({"query": ""}))
show("unicode", lambda: arx.invoke({"query": "量子 🦉"}))
show("oversized 200k", lambda: arx.invoke({"query": "x" * 200_000}))
show("malformed: missing", lambda: arx.invoke({}))
show("malformed: int", lambda: arx.invoke({"query": 5}))
common.ctl(arxiv="html"); show("upstream non-XML", lambda: arx.invoke({"query": "a"})); common.ctl(arxiv="ok")
j = lambda **k: cit.invoke({"paper_json": json.dumps(k)})
show("cit normal", lambda: j(title="T", authors=["A B"], year="2026", url="u"))
show("cit year int", lambda: j(title="T", authors=["A B"], year=2026, url="u"))
show("cit authors as string", lambda: j(title="T", authors="John Doe", year="2026", url="u"))
show("cit missing keys", lambda: j(title="T"))
show("cit extra key (abstract/published, as arxiv returns)", lambda: j(title="T", authors=["A B"], url="u", published="2026-01-01", abstract="x"))
show("cit not JSON", lambda: cit.invoke({"paper_json": "nope"}))
show("cit empty", lambda: cit.invoke({"paper_json": ""}))
show("cit JSON array", lambda: cit.invoke({"paper_json": "[1]"}))
show("cit JSON in code fence", lambda: cit.invoke({"paper_json": "```json\n{}\n```"}))
show("cit unicode", lambda: j(title="量子", authors=["José Álvarez"], year="2026", url="u"))
show("cit oversized", lambda: j(title="y" * 1_000_000, authors=["A B"], year="2026", url="u"))

# cost of re-importing the server module on every call
t = time.time()
for _ in range(20): j(title="T", authors=["A B"], year="2026", url="u")
print(f"- re-import per call: {(time.time()-t)/20*1000:.0f} ms per citation")

# Brave
print("\nBrave, no key:")
brave = mc.get_remote_mcp_tools()[0]
show("normal", lambda: brave.invoke({"query": "owls"}))
settings.BRAVE_API_KEY = "fake-brave-key-0000"
_Client = httpx.Client
def with_handler(h):
    mc_httpx = lambda *a, **k: _Client(*a, **{**k, "transport": httpx.MockTransport(h)})
    httpx.Client = mc_httpx
    return mc.get_remote_mcp_tools()[0]
seen = []
for label, q, resp in [
    ("normal", "owls", httpx.Response(200, json={"web": {"results": [{"title": "t", "url": "u", "description": "d"}]}})),
    ("empty query", "", httpx.Response(422, json={})),
    ("unicode", "量子 🦉", httpx.Response(200, json={"web": {"results": []}})),
    ("oversized 100k", "x " * 50_000, httpx.Response(200, json={})),
    ("429", "a", httpx.Response(429)),
    ("non-JSON 200", "a", httpx.Response(200, text="<html>")),
    ("web: null", "a", httpx.Response(200, json={"web": None})),
    ("huge snippets", "a", httpx.Response(200, json={"web": {"results": [{"title": "t", "url": "u", "description": "z" * 2_000_000}]}})),
]:
    def h(req, resp=resp):
        seen.append(len(str(req.url))); return resp
    b = with_handler(h)
    show(label, lambda: b.invoke({"query": q}))
    httpx.Client = _Client
print("largest URL sent:", max(seen))

print("\nReadme smoke command (tools[0].run):")
show("README", lambda: mc.get_local_mcp_tools()[0].run("LangGraph"))

# builtin tools
print("\nbuiltin tools:")
from tools.builtin_tools import get_builtin_tools
settings.TAVILY_API_KEY = ""
print("without TAVILY key:", [t.name for t in get_builtin_tools()])
settings.TAVILY_API_KEY = os.environ["TAVILY_API_KEY"] = "tvly-fake-000000000000"
ts = get_builtin_tools()
print("with TAVILY key:", [t.name for t in ts])
import wikipedia.wikipedia as W
print("wikipedia API_URL:", W.API_URL)
w = ts[-1]
for label, q in [("empty", ""), ("unicode", "量子 🦉"), ("oversized", "x" * 100_000)]:
    show("wiki " + label, lambda: w.invoke({"query": q}))
for mode in ["503"]:
    common.ctl(wiki=mode); show("wiki upstream 503", lambda: w.invoke({"query": "owls"}))
common.ctl(wiki="sleep:45")
t = time.time(); show("wiki upstream stalls 45s", lambda: w.invoke({"query": "owls2"})); print(f"  blocked {time.time()-t:.0f}s (no client timeout)")
