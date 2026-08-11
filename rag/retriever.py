"""
rag/retriever.py
─────────────────
RAG (Retrieval-Augmented Generation) pipeline:

  1. DocumentIngester  – chunks text and embeds it into ChromaDB
  2. RAGRetrieverTool  – a LangChain tool that queries the vector store

The agent dynamically adds documents to the vector store during research,
then retrieves relevant chunks when writing the final report.

Architecture:
  web content → chunking → OpenRouter embeddings → ChromaDB → semantic search
"""

from __future__ import annotations

from typing import Type

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain.tools import BaseTool
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from pydantic import BaseModel, Field

from config import settings

# ── Embedding model ───────────────────────────────────────────────────────────

def _get_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=settings.EMBEDDING_MODEL,
        openai_api_key=settings.OPENAI_API_KEY,
        openai_api_base=settings.OPENAI_API_BASE,
    )


# ── Vector store (ChromaDB) ───────────────────────────────────────────────────

_vector_store: Chroma | None = None


def get_vector_store() -> Chroma:
    """Returns (or lazily creates) the ChromaDB vector store."""
    global _vector_store
    if _vector_store is None:
        _vector_store = Chroma(
            collection_name="research_documents",
            embedding_function=_get_embeddings(),
            persist_directory=settings.CHROMA_PERSIST_DIR,
        )
    return _vector_store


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
        self.store.add_documents(documents)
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
        results = store.similarity_search(query, k=settings.MAX_RAG_CHUNKS)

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
