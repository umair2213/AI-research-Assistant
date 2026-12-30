"""Things that should hold: UI key never persisted; plus RAG-redundancy and config-value checks."""
import os, sys, logging, json; logging.disable(logging.CRITICAL)
here = os.path.dirname(os.path.abspath(__file__)); os.environ["C_DIR"] = here
import common
os.environ["C_HIST"] = os.path.join(common.DATA, "sessions", "history.json")
from streamlit.testing.v1 import AppTest
common.reset()
KEY = "sk-FAKE-uitypedkey-9999999999"
common.ctl(script=[{"content": "ok"}, {"tool_calls": [{"name": "arxiv_search_mcp", "args": {"query": "owls"}}]},
                   {"content": "done"}, {"content": "# Report without any retrieval"}])
at = AppTest.from_file(os.path.join(here, "t04_wrapper.py"), default_timeout=60); at.run()
at.text_input(key="apikey_openrouter").set_value(KEY).run()
at.chat_input[0].set_value("owls").run()
chats = [r for r in common.log() if r["kind"] == "chat"]
last = chats[-1]["body"]["messages"]
print("reporter made a rag_retriever call:", any("rag_retriever" in json.dumps(m.get("tool_calls", "")) for m in last))
print("reporter prompt already contains raw tool output:", any(m["role"] == "tool" and "Fake Paper" in m["content"] for m in last))
print("saved report:", json.load(open(os.environ["C_HIST"]))[-1]["report"])
hits = [os.path.join(d, f) for d, _, fs in os.walk(common.DATA) for f in fs if KEY.encode() in open(os.path.join(d, f), "rb").read()]
print("UI-typed key found in persisted files:", hits or "none")
from rag.retriever import RAGRetrieverTool
from config import settings
from config.llm import make_config, use_config
settings.MAX_RAG_CHUNKS = 0
with use_config(make_config("openrouter", "", KEY)):
    try: print("MAX_RAG_CHUNKS=0 ->", RAGRetrieverTool()._run("owls")[:80])
    except Exception as e: print("MAX_RAG_CHUNKS=0 ->", type(e).__name__, str(e)[:100])
