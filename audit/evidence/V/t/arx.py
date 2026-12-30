import urllib.request,urllib.parse,time,re,xml.etree.ElementTree as ET
ns={"a":"http://www.w3.org/2005/Atom","o":"http://a9.com/-/spec/opensearch/1.1/"}
q="retrieval augmented generation"
for lab,expr,sort in [("app",'all:'+urllib.parse.quote(q),"submittedDate"),("app-expr relevance",'all:'+urllib.parse.quote(q),"relevance"),
  ("AND date",urllib.parse.quote(" AND ".join("all:"+w for w in q.split())),"submittedDate"),("phrase date",urllib.parse.quote('all:"%s"'%q),"submittedDate"),
  ("OR date",urllib.parse.quote(" OR ".join("all:"+w for w in q.split())),"submittedDate")]:
    for attempt in range(3):
        time.sleep(4)
        try:
            r=urllib.request.urlopen(f"http://export.arxiv.org/api/query?search_query={expr}&start=0&max_results=5&sortBy={sort}&sortOrder=descending",timeout=30); x=ET.fromstring(r.read()); break
        except Exception as e: err=e; x=None; time.sleep(20)
    if x is None: print(lab,"ERR",err); continue
    es=x.findall("a:entry",ns)
    full=sum(all(w in (e.find("a:title",ns).text+e.find("a:summary",ns).text).lower() for w in ("retriev","augment","generat")) for e in es)
    print(lab,"total",x.find("o:totalResults",ns).text,"all-terms",full,"/",len(es),r.geturl()[:5],[" ".join(e.find("a:title",ns).text.split())[:50] for e in es[:3]])
