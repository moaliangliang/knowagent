from abc import ABC, abstractmethod
from typing import Any

from app.db.vector_store import VectorStore
from app.rag.embedding import embed_query


class Retriever(ABC):
    """Abstract retriever interface for future upgrades (Hybrid Search, etc.)."""

    @abstractmethod
    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        pass


class VectorRetriever(Retriever):
    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5,
                 user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        query_embedding = embed_query(query)
        return self.store.similarity_search(query_embedding, k=k, user_id=user_id, user_role=user_role)


def rewrite_query(question: str, history: list[dict] | None = None) -> str:
    """Rewrite multi-turn context into a standalone question."""
    if not history:
        return question
    # For Plan B, use the most recent user question directly
    # Future: use LLM to condense history context
    return question
