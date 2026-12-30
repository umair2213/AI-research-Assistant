"""C-xx: embedding configuration changes, collection naming, UI vs CLI, dimension change, offline local model."""
import os, sys, logging; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config import llm
from config.llm import make_config, env_config, embedding_collection_name, use_config
from rag.retriever import DocumentIngester, RAGRetrieverTool, _vector_stores

common.reset()
os.environ["EMBEDDING_MODEL"] = "openai/text-embedding-3-large"
os.environ["LLM_PROVIDER"] = "openrouter"
cli, ui = env_config(), make_config("openrouter", "")
print("EMBEDDING_MODEL set. CLI collection:", embedding_collection_name(cli), "| UI collection:", embedding_collection_name(ui))
del os.environ["LLM_PROVIDER"]
print("EMBEDDING_MODEL set, LLM_PROVIDER unset ->", env_config().embedding_model, "(EMBEDDING_MODEL silently ignored)")
os.environ["LLM_PROVIDER"] = "openrouter"
names = []
for m in ["sentence-transformers/paraphrase-multilingual-mpnet-base-v2", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"]:
    os.environ["EMBEDDING_MODEL"] = m; names.append(embedding_collection_name(env_config()))
print("two different models ->", names, "collide:", names[0] == names[1])
for m in ["vendor/model-1.5", "vendor/model-1-5"]:
    os.environ["EMBEDDING_MODEL"] = m; print("  ", m, "->", embedding_collection_name(env_config()))
os.environ["EMBEDDING_MODEL"] = "x" * 3 + "\u00e9"
try: print("odd value ->", embedding_collection_name(env_config()))
except Exception as e: print(e)
del os.environ["EMBEDDING_MODEL"]

# same collection, different vector size (e.g. provider changes the model, or two ids collide)
c = make_config("openrouter", "", "sk-FAKE-one-000000000")
with use_config(c):
    common.ctl(embed_dim=64); DocumentIngester().ingest("alpha " * 50, "a")
    common.ctl(embed_dim=32)
    for label, fn in [("ingest", lambda: DocumentIngester().ingest("beta " * 50, "b")), ("query", lambda: RAGRetrieverTool()._run("alpha"))]:
        try: fn(); print(label, "ok")
        except Exception as e: print(f"dimension 64->32 on {label}: {type(e).__name__}: {str(e)[:120]}")
    common.ctl(embed_dim=64)
    print("\nbig single ingest:")
    for n in (1_000_000, 8_000_000):
        try: print(f"  {n:,} chars -> {DocumentIngester().ingest('word ' * (n//5), 'big')} chunks")
        except Exception as e: print(f"  {n:,} chars -> {type(e).__name__}: {str(e)[:120]}")
    for label, t in [("empty", ""), ("whitespace", "   \n " * 100), ("unicode", "量子🦉" * 500), ("lone surrogate", "abc \ud800 " * 50)]:
        try: print(f"  {label}: {DocumentIngester().ingest(t, label)} chunks")
        except Exception as e: print(f"  {label}: {type(e).__name__}: {str(e)[:120]}")
    for label, q in [("empty", ""), ("unicode", "量子🦉"), ("oversized 1MB", "q " * 500_000)]:
        try: print(f"  query {label}: {len(RAGRetrieverTool()._run(q))} chars returned")
        except Exception as e: print(f"  query {label}: {type(e).__name__}: {str(e)[:120]}")
    try: print("  invoke with no query:", RAGRetrieverTool().invoke({}))
    except Exception as e: print("  invoke with no query:", type(e).__name__)
