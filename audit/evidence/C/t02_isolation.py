"""C-02/03/04: shared collection across runs, duplicates, self re-ingestion, junk ingestion, provenance."""
import collections
import common
common.load_app()
from config.llm import make_config
from agents.research_graph import run_research
from rag.retriever import get_vector_store, RAGRetrieverTool

def tool_outputs(name):
    out = []
    for r in common.log():
        if r.get("kind") == "chat":
            for m in r["body"]["messages"]:
                if m["role"] == "tool" and name in m.get("tool_call_id", "") + str(m.get("content", ""))[:0] or \
                   (m["role"] == "tool" and str(m.get("content", "")).startswith("[Chunk")):
                    out.append(m["content"])
    return out

def run(topic, research_text, research_tool_calls=()):
    common.reset()
    script = [{"content": "ok"}]
    for calls in research_tool_calls:
        script.append({"tool_calls": calls})
    script += [{"content": research_text},
               {"tool_calls": [{"name": "rag_retriever", "args": {"query": topic}}]},
               {"content": "# report"}]
    common.ctl(script=script)
    run_research(topic, llm_config=make_config("openrouter", "", "sk-FAKE-one-000000000"))
    return tool_outputs("rag_retriever")[-1]

def stats(label):
    d = get_vector_store().get()
    c = collections.Counter(d["documents"])
    src = collections.Counter(str(m.get("source") if m else None) for m in d["metadatas"])
    print(f"{label}: chunks={len(d['ids'])} distinct={len(c)} sources={dict(src)}")

secret = ("CONFIDENTIAL-ALICE acquisition target is Initech; valuation notes about merger strategy. " * 4)
run("merger strategy for Initech", secret)
stats("after run 1 (user Alice)")
ctx = run("merger strategy overview", "Bob gathered nothing useful. " * 10)
print("run 2 (other user) rag_retriever returned Alice's text:", "CONFIDENTIAL-ALICE" in ctx)
print("   first chunk header:", ctx.splitlines()[0])
stats("after run 2")

print("\n-- duplicates: same research output 6 times --")
page = "Penguins huddle to conserve heat during antarctic winter storms. " * 6
for i in range(6):
    run("penguin huddle", page)
res = RAGRetrieverTool()._run("penguins huddle antarctic winter")
chunks = [c.split("\n", 1)[1] for c in res.split("\n\n---\n\n")]
print(f"top-{len(chunks)} retrieval: distinct texts = {len(set(chunks))}")
stats("after 6 identical runs")

print("\n-- researcher consults rag_retriever: retrieved chunks are re-ingested --")
for i in range(3):
    before = len(get_vector_store().get()["ids"])
    run("penguin huddle", "short", research_tool_calls=[[{"name": "rag_retriever", "args": {"query": "penguins"}}]])
    after = len(get_vector_store().get()["ids"])
    print(f"   run {i+1}: +{after-before} chunks from a run that fetched nothing new")
stats("after")

print("\n-- error strings are indexed as research data --")
run("zebra", "short", research_tool_calls=[[{"name": "web_scraper", "args": {"url": "http://nope.invalid/" + "a"*200}}]])
d = get_vector_store().get()
bad = [(t[:80], m) for t, m in zip(d["documents"], d["metadatas"]) if "ERROR" in t and "web" in str(m)]
print("   error chunks:", len(bad), bad[:1])
