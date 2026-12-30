"""What exactly does one run with a single research answer index?"""
import collections, common
common.load_app()
from config.llm import make_config, use_config
from agents.research_graph import run_research
from rag.retriever import get_vector_store
cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")
common.reset()
text = "UNIQUE-RESEARCH-ANSWER about owls and their silent flight feathers. " * 4
common.ctl(script=[{"content": "ok"}, {"content": text}, {"content": "# report"}])
st = run_research("owls", llm_config=cfg)
print("messages in final state:", [(type(m).__name__, len(m.content), m.content[:25]) for m in st["messages"]])
with use_config(cfg):
    d = get_vector_store().get()
for (t, n) in collections.Counter(d["documents"]).items():
    print(n, "x", repr(t[:60]), len(t))
print("embed calls:", [r["n"] for r in common.log() if r.get("kind") == "embed"])
