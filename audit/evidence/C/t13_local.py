"""Anthropic path: local MiniLM embeddings, with a warm model cache and on a fresh machine without egress."""
import os, sys, time, logging; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config.llm import make_config, use_config
from rag.retriever import DocumentIngester, RAGRetrieverTool
with use_config(make_config("anthropic", "", "sk-ant-FAKE-000000000000")):
    try:
        t=time.time(); DocumentIngester().ingest("Owls fly silently because of serrated feathers. "*5, "a")
        print("ingest+query ok:", "serrated" in RAGRetrieverTool()._run("why are owls quiet"), f"{time.time()-t:.1f}s")
    except Exception as e:
        print(f"{type(e).__name__}: {str(e)[:200]}")
