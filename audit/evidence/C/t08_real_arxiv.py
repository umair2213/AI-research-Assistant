"""A few ordinary requests to the public arXiv API (generic queries only)."""
import os, sys, json, time, importlib.util, urllib.request
os.environ["REAL_NET"] = "1"
import common
spec = importlib.util.spec_from_file_location("srv", os.path.join(common.APP, "mcp_server/research_mcp_server.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
r = urllib.request.urlopen("http://export.arxiv.org/api/query?search_query=all:owls&max_results=1", timeout=20)
print("requested over http, final url scheme:", r.geturl().split(":")[0])
for label, kw in [("normal", dict(query="retrieval augmented generation", max_results=2)),
                  ("max_results=-1", dict(query="owls", max_results=-1))]:
    time.sleep(4)
    out = json.loads(m.fetch_arxiv_papers(**kw))
    print(label, "->", json.dumps(out)[:260])
