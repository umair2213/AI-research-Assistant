"""Two concurrent runs in one process: where do progress events go?"""
import tempfile, threading, time
from common import *
from config import settings
from agents.research_graph import run_research
import agents.research_graph as G
settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_")
script({"supervisor": [{"sleep": 1, "content": "A-PRIVATE-THOUGHT about SECRET-TOPIC-OF-USER-A"}, {"sleep": 0}], "researcher": [{"sleep": 2}, {"sleep": 0.2}]})
A, B = [], []
ta = threading.Thread(target=run_research, args=("SECRET-TOPIC-OF-USER-A",), kwargs={"status_callback": A.append}); ta.start()
time.sleep(0.4)
tb = threading.Thread(target=run_research, args=("topic of user B",), kwargs={"status_callback": B.append}); tb.start()
ta.join(); tb.join()
for n, ev in (("A", A), ("B", B)):
    print(n, "events:", len(ev), [e["type"] for e in ev])
print("B received A's topic/events:", any("SECRET-TOPIC-OF-USER-A" in e.get("message","") for e in B), "| A got 'complete':", any(e["type"]=="complete" for e in A))
print("B event carrying A text:", [e for e in B if "A-PRIVATE" in e.get("message","")][:1])
