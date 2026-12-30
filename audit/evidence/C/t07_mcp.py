"""MCP server exercised through a real MCP client over stdio (arXiv simulated via http_proxy -> fake)."""
import asyncio, json, os, sys, time
import common
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

ENV = {**os.environ, "http_proxy": common.FAKE, "no_proxy": "127.0.0.1", "FASTMCP_CHECK_FOR_UPDATES": "off",
       "FASTMCP_SHOW_SERVER_BANNER": "false"}
SERVER = os.path.join(common.APP, "mcp_server", "research_mcp_server.py")

async def call(c, label, name, args):
    before = sum(r.get("kind") == "proxy" for r in common.log())
    t = time.time()
    try:
        r = await c.call_tool(name, args, raise_on_error=False, timeout=30)
        txt = r.content[0].text if r.content else ""
        out = f"isError={r.is_error} {txt[:150]!r}" + (f" …({len(txt)} chars)" if len(txt) > 150 else "")
    except Exception as e:
        out = f"EXCEPTION {type(e).__name__}: {str(e)[:150]}"
    px = [r for r in common.log() if r.get("kind") == "proxy"][before:]
    sent = f" [upstream: {px[-1]['path'].split('api/query')[-1][:90]} len={px[-1]['len']}]" if px else " [no upstream call]"
    print(f"- {label}: {out} ({time.time()-t:.1f}s){sent if name=='fetch_arxiv_papers' else ''}")

async def main():
    common.reset()
    async with Client(PythonStdioTransport(SERVER, env=ENV, cwd="/", log_file=__import__("pathlib").Path(common.DATA)/"srv.err")) as c:
        print("server:", c.initialize_result.serverInfo.name, c.initialize_result.protocolVersion)
        for t in await c.list_tools():
            print("TOOL", t.name, json.dumps(t.inputSchema))
            print("     description has Args section:", "Args:" in (t.description or ""))
        print("RESOURCES", [str(r.uri) for r in await c.list_resources()], (await c.read_resource("info://server"))[0].text.replace("\n","")[:120])
        F = "fetch_arxiv_papers"
        await call(c, "normal", F, {"query": "owls", "max_results": 1})
        await call(c, "empty query", F, {"query": ""})
        await call(c, "max_results=-1", F, {"query": "a", "max_results": -1})
        await call(c, "max_results=0", F, {"query": "a", "max_results": 0})
        await call(c, "max_results=10**9", F, {"query": "a", "max_results": 10**9})
        await call(c, "max_results='abc'", F, {"query": "a", "max_results": "abc"})
        await call(c, "missing query", F, {})
        await call(c, "extra arg", F, {"query": "a", "zzz": 1})
        await call(c, "unicode", F, {"query": "量子 🦉 é&max_results=999"})
        await call(c, "lone NUL/newline", F, {"query": "a\x00\nb"})
        await call(c, "oversized 200k", F, {"query": "x" * 200_000})
        for mode in ["503", "html", "truncated", "emptytitle", "errorentry"]:
            common.ctl(arxiv=mode)
            await call(c, f"upstream={mode}", F, {"query": "a"})
        common.ctl(arxiv="ok")
        C = "format_citation"
        base = {"title": "T", "year": "2026", "url": "http://x"}
        for label, a in [("normal 2 authors", ["John Ronald Doe", "Jane Roe"]), ("no authors", []), ("single-word author", ["Plato"]),
                         ("author ''", [""]), ("author whitespace", ["   "]), ("'Last, First' form", ["Doe, John"]),
                         ("suffix", ["Martin King Jr."]), ("8 authors", [f"A{i} B{i}" for i in range(8)]), ("unicode", ["José Álvarez"])]:
            await call(c, label, C, {**base, "authors": a})
        await call(c, "authors as string", C, {**base, "authors": "John Doe"})
        await call(c, "year as int", C, {**base, "year": 2026, "authors": ["A B"]})
        await call(c, "missing all", C, {})
        await call(c, "oversized title 1MB", C, {**base, "title": "y" * 1_000_000, "authors": ["A B"]})
        await call(c, "unknown tool", "nope", {})
        await call(c, "server still alive", C, {**base, "authors": ["A B"]})
    err = open(os.path.join(common.DATA, "srv.err")).read()
    print("server stderr lines:", len(err.splitlines()), "| tracebacks:", err.count("Traceback"))

asyncio.run(main())
