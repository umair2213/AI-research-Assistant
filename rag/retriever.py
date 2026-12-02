"""
rag/retriever.py
─────────────────
RAG (Retrieval-Augmented Generation) pipeline:

  1. DocumentIngester  – chunks text and embeds it into ChromaDB
  2. RAGRetrieverTool  – a LangChain tool that queries the vector store

The agent dynamically adds documents to the vector store during research,
then retrieves relevant chunks when writing the final report.

Architecture:
  web content → chunking → embeddings (provider-specific) → ChromaDB → semantic search
"""

from __future__ import annotations

import time
from typing import Type

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain.tools import BaseTool
from langchain_chroma import Chroma
from langchain_core.documents import Document
from pydantic import BaseModel, Field

from config import settings
from config.llm import build_embeddings, current_config, embedding_collection_name
from config.logging_setup import get_logger

log = get_logger("rag")

# ── Vector store (ChromaDB) ───────────────────────────────────────────────────

# One Chroma store per embedding space, so vectors from different models never mix.
_vector_stores: dict[str, Chroma] = {}


def get_vector_store() -> Chroma:
    """Returns (or lazily creates) the ChromaDB store for the active provider's embeddings."""
    config = current_config()
    name = embedding_collection_name(config)
    if name not in _vector_stores:
        _vector_stores[name] = Chroma(
            collection_name=name,
            embedding_function=build_embeddings(config),
            persist_directory=settings.CHROMA_PERSIST_DIR,
        )
    return _vector_stores[name]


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
            self.store.add_documents(documents)
        log.debug("ingest source=%s chars=%d chunks=%d", source, len(text), len(chunks))
        return len(chunks)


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
        store = get_vector_store()
        started = time.perf_counter()
        results = store.similarity_search(query, k=settings.MAX_RAG_CHUNKS)
        log.info("rag search query_chars=%d k=%d results=%d in %.2fs",
                 len(query), settings.MAX_RAG_CHUNKS, len(results), time.perf_counter() - started)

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
