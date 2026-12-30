import os, tempfile, time
from common import *
from config import settings, llm as L
from agents.research_graph import run_research
from agents.report_editor import edit_report
import rag.retriever as R
def fresh():
    settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_"); R._vector_stores.clear()
default = L.make_config("anthropic", "", "fake-anthropic-key-000")
print("UI default anthropic model:", default.model)
for label, fn in [("research", lambda: run_research("solar", llm_config=default)),
                  ("edit", lambda: edit_report("# R\nbody", "shorten", default))]:
    fresh(); script({}); t = time.time()
    try: fn(); print(f"[default model, {label}] OK")
    except Exception as e: print(f"[default model, {label}] FAILED {type(e).__name__}: {e!s:.90} after {time.time()-t:.1f}s; HTTP requests sent={len(reqs())}")
cfg = L.LLMConfig("anthropic", "fake-anthropic-key-000", "claude-sonnet-4-5", None)
for label, blocks in [("A1 single text block", "# R"),
                      ("A2 two text blocks", [{"type": "text", "text": "# Report\n"}, {"type": "text", "text": "body"}]),
                      ("A3 thinking + text", [{"type": "thinking", "thinking": "hmm", "signature": "s"}, {"type": "text", "text": "# Report\nbody"}])]:
    fresh(); script({"reporter": [{"content": blocks}]})
    s = run_research("solar", llm_config=cfg)
    print(f"[{label}] report={s['report']!r} last.content_type={type(s['messages'][-1].content).__name__}")
fresh(); script({"researcher": [{"content": [{"type": "text", "text": "I will search."}, {"type": "tool_use", "id": "tu_1", "name": "format_citation_mcp", "input": {"paper_json": "x"}}], "finish_reason": "tool_use"}]})
s = run_research("solar", llm_config=cfg); print("[A4 anthropic tool loop] ok, report_len", len(s["report"]))
print("== provider selection ==")
def env(**kw):
    for k in ("LLM_PROVIDER","LLM_MODEL","EMBEDDING_MODEL","OPENROUTER_API_KEY","OPENAI_API_KEY","GEMINI_API_KEY","GOOGLE_API_KEY","ANTHROPIC_API_KEY"):
        os.environ.pop(k, None)
    os.environ.update(kw)
    try:
        c = L.env_config(); print(f"   {kw} -> provider={c.provider} model={c.model} emb={c.embedding_model} ready={c.is_ready}")
    except Exception as e:
        print(f"   {kw} -> {type(e).__name__}: {e}")
env(OPENAI_API_KEY="k-openai-0000", LLM_MODEL="google/gemma-4-26b-a4b-it:free")
env(OPENAI_API_KEY="k-openai-0000", EMBEDDING_MODEL="text-embedding-3-large")
env(LLM_PROVIDER="openai", OPENAI_API_KEY="k-openai-0000", EMBEDDING_MODEL="text-embedding-3-large")
print("   same env: CLI collection", L.embedding_collection_name(L.env_config()), "| UI collection", L.embedding_collection_name(L.make_config("openai","")))
env(GOOGLE_API_KEY="google-maps-key-000")
env(OPENROUTER_API_KEY="sk-or-v1-xxxxxxxx")
env(LLM_PROVIDER="gemeni")
env(LLM_PROVIDER="anthropic", OPENAI_API_KEY="k-openai-0000")
env()
