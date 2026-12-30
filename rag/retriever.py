"""
rag/retriever.py
─────────────────
RAG (Retrieval-Augmented Generation) pipeline:

  1. DocumentIngester  – chunks text and embeds it into ChromaDB
  2. RAGRetrieverTool  – a LangChain tool that queries the vector store

Every research run gets its own in-memory collection, deleted when the run ends,
so runs never read each other's data. Only the ChromaDB client is shared; the
embedding function (which holds the API key) is built for each run.

Architecture:
  web content → chunking → embeddings (provider-specific) → ChromaDB → semantic search
"""

from __future__ import annotations

import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional, Type

import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain.tools import BaseTool
from langchain_chroma import Chroma
from langchain_core.documents import Document
from pydantic import BaseModel, Field

from config import settings
from config.llm import build_embeddings, current_config, embedding_collection_name
from config.logging_setup import get_logger, safe_error
from config.runtime import invoke_with_retry

log = get_logger("rag")

# ── Vector store (ChromaDB) ───────────────────────────────────────────────────

_lock = threading.Lock()  # first-time client and collection creation is not thread-safe
_client = None
_run_store: ContextVar[Optional[dict]] = ContextVar("run_store", default=None)


def _new_store(name: str) -> Chroma:
    global _client
    config = current_config()
    embeddings = build_embeddings(config)
    with _lock:
        if _client is None:
            _client = chromadb.EphemeralClient()
        return Chroma(collection_name=name, embedding_function=embeddings, client=_client)


def get_vector_store() -> Chroma:
    """The store of the run in progress (created on first use)."""
    holder = _run_store.get()
    if holder is None:  # outside a run (scripts, tests): one collection per embedding space
        return _new_store(embedding_collection_name(current_config()))
    with holder["lock"]:
        if holder["store"] is None:
            holder["store"] = _new_store(f"run-{uuid.uuid4().hex}")
        return holder["store"]


@contextmanager
def knowledge_base() -> Iterator[None]:
    """A private, temporary knowledge base for one research run."""
    holder: dict = {"store": None, "lock": threading.Lock()}
    token = _run_store.set(holder)
    try:
        yield
    finally:
        _run_store.reset(token)
        if holder["store"] is not None:
            try:
                with _lock:
                    holder["store"].delete_collection()
            except Exception as exc:
                log.warning("could not delete run collection: %s", safe_error(exc))


# ── Document Ingester ─────────────────────────────────────────────────────────

class DocumentIngester:
    """
    Splits raw text into overlapping chunks and stores them in ChromaDB.

    Uses RecursiveCharacterTextSplitter — the standard LangChain splitter
    that respects sentence / paragraph boundaries.
    """

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 150):
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            length_function=len,
        )
        self.store = get_vector_store()

    def ingest(self, text: str, source: str = "unknown") -> int:
        """
        Ingests text into the vector store.

        Args:
            text:   Raw text content to embed
            source: Metadata tag (URL or tool name) for provenance

        Returns:
            Number of chunks stored
        """
        chunks = self.splitter.split_text(text)
        documents = [
            Document(page_content=chunk, metadata={"source": source})
            for chunk in chunks
        ]
        if documents:
            invoke_with_retry(lambda: self.store.add_documents(documents), settings.LLM_TIMEOUT)
        log.debug("ingest chars=%d chunks=%d", len(text), len(chunks))
        return len(chunks)


def search(query: str) -> list[Document]:
    """Semantic search in the current knowledge base, with a timer and retries."""
    store = get_vector_store()
    started = time.perf_counter()
    results = invoke_with_retry(
        lambda: store.similarity_search(query, k=settings.MAX_RAG_CHUNKS), settings.LLM_TIMEOUT)
    log.info("rag search query_chars=%d k=%d results=%d in %.2fs",
             len(query), settings.MAX_RAG_CHUNKS, len(results), time.perf_counter() - started)
    return results


# ── RAG Retriever Tool (LangChain BaseTool) ───────────────────────────────────

class RAGQueryInput(BaseModel):
    query: str = Field(description="Semantic search query to retrieve relevant document chunks.")


class RAGRetrieverTool(BaseTool):
    """
    LangChain tool that performs semantic search over the vector store.

    When the agent has collected web content earlier in the conversation,
    this tool retrieves the most relevant chunks for report writing.
    """

    name: str = "rag_retriever"
    description: str = (
        "Retrieves relevant text chunks from the research knowledge base "
        "using semantic (vector) search. Use this when you need to recall "
        "specific facts from previously fetched web pages."
    )
    args_schema: Type[BaseModel] = RAGQueryInput

    def _run(self, query: str) -> str:
        results = search(query)

        if not results:
            return "No relevant documents found in the knowledge base yet."

        formatted_chunks = []
        for i, doc in enumerate(results, 1):
            source = doc.metadata.get("source", "unknown")
            formatted_chunks.append(
                f"[Chunk {i} | Source: {source}]\n{doc.page_content}"
            )

        return "\n\n---\n\n".join(formatted_chunks)

    async def _arun(self, query: str) -> str:
        return self._run(query)


def get_rag_tools() -> list:
    """Returns RAG tools ready to bind to a LangGraph agent."""
    return [RAGRetrieverTool()]
