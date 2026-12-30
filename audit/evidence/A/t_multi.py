from common import *
import threading, time
from agents.research_graph import run_research
from config.llm import make_config
M="google/gemma-4-26b-a4b-it:free"
A=make_config("openrouter",M,"sk-or-v1-USERAKEY000000000000"); B=make_config("openrouter",M,"sk-or-v1-USERBKEY000000000000")
# --- 1 & 2: user B's embeddings billed to user A's UI key; A's content served to B
post("/_reset"); post("/_script",[{"content":"plan"},{"tool_calls":[{"name":"web_scraper","args":{"url":"http://127.0.0.1:8632/inject"}}]},{"content":"done"},{"content":"# A"}])
run_research("topic of user A", llm_config=A)
n=len(llm_log())
post("/_script",[{"content":"plan"},{"content":"done"},{"tool_calls":[{"name":"rag_retriever","args":{"query":"anything"}}]},{"content":"# B"}])
run_research("unrelated topic of user B", llm_config=B)
new=llm_log()[n:]
for kind in ("chat","embeddings"):
    who=[("A" if "USERAKEY" in c["auth"] else "B") for c in new if kind in c["path"]]
    print(f"K1 user B run: {kind} requests authorised with key of ->", who)
tool=[m for c in new if "body" in c for m in c["body"]["messages"] if m["role"]=="tool"]
print("R1 user A's scraped page reaches user B's model via rag_retriever:", any("HIDDEN-TEXT-CANARY" in m["content"] for m in tool), "| source tag:", sorted({l.split("Source: ")[1].rstrip("]") for m in tool for l in m["content"].splitlines() if l.startswith("[Chunk")}))
# --- 3: concurrent sessions share the progress callback
post("/_reset"); post("/_script",[{"sleep":1.5,"echo":True,"loop":True}])
ev={"A":[],"B":[]}
ta=threading.Thread(target=run_research,args=("PRIVATE-TOPIC-ALPHA",ev["A"].append,A))
tb=threading.Thread(target=run_research,args=("PRIVATE-TOPIC-BRAVO",ev["B"].append,B))
ta.start(); time.sleep(0.6); tb.start(); ta.join(); tb.join()
for who,other in (("A","BRAVO"),("B","ALPHA")):
    print(f"C1 session {who}: {len(ev[who])} events, events mentioning the other session's topic: {sum(other in e.get('message','') for e in ev[who])}; node events: {[e.get('node') for e in ev[who] if e['type']=='node_done']}")
