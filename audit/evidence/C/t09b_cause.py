"""Separate the two causes: query expression vs sort order (public arXiv, generic query)."""
import time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
ns = {"a": "http://www.w3.org/2005/Atom"}
q = "retrieval augmented generation"
for label, expr, sort in [("app expression, sortBy=relevance", "all:" + q, "relevance"),
                          ("AND expression, sortBy=submittedDate", " AND ".join("all:"+w for w in q.split()), "submittedDate")]:
    time.sleep(5)
    u = f"https://export.arxiv.org/api/query?search_query={urllib.parse.quote(expr)}&max_results=5&sortBy={sort}&sortOrder=descending"
    x = ET.fromstring(urllib.request.urlopen(u, timeout=20).read())
    print(label)
    for e in x.findall("a:entry", ns): print("    ", e.find("a:published", ns).text[:10], " ".join(e.find("a:title", ns).text.split())[:90])
