"""Are fetch_arxiv_papers results on-topic? Compare the app's query form with an AND query (public arXiv, generic queries)."""
import os, json, time, importlib.util, urllib.request, urllib.parse, xml.etree.ElementTree as ET
os.environ["REAL_NET"] = "1"
import common
spec = importlib.util.spec_from_file_location("srv", os.path.join(common.APP, "mcp_server/research_mcp_server.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
words = lambda q: [w.lower() for w in q.split()]
def on_topic(q, papers):  # crude: title+abstract mention at least all but one of the query words
    return sum(sum(w.rstrip('s') in (p["title"]+" "+p["abstract"]).lower() for w in words(q)) >= len(words(q))-0 for p in papers)
for q in ["retrieval augmented generation", "LangGraph multi-agent systems"]:
    time.sleep(5)
    out = json.loads(m.fetch_arxiv_papers(q, max_results=5))
    if "error" in out: print(q, out); continue
    print(f"APP  {q!r}: {on_topic(q, out['papers'])}/5 mention all query words")
    for p in out["papers"]: print("       ", p["published"], p["title"][:90])
    time.sleep(5)
    expr = urllib.parse.quote(" AND ".join(f"all:{w}" for w in q.split()))
    x = ET.fromstring(urllib.request.urlopen(f"https://export.arxiv.org/api/query?search_query={expr}&max_results=5&sortBy=relevance", timeout=20).read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    print(f"REF  AND+relevance:")
    for e in x.findall("a:entry", ns): print("       ", e.find("a:published", ns).text[:10], " ".join(e.find("a:title", ns).text.split())[:90])
