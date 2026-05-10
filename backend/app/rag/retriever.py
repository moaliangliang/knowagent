from abc import ABC, abstractmethod
from typing import Any

import jieba
from rank_bm25 import BM25Okapi

from app.db.models import SessionLocal
from app.db.vector_store import VectorStore
from app.rag.embedding import embed_query
from sqlalchemy import text


class Retriever(ABC):
    """Abstract retriever interface."""

    @abstractmethod
    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        pass


class VectorRetriever(Retriever):
    """Pure vector similarity retriever (kept for backward compatibility)."""

    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5,
                 user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        query_embedding = embed_query(query)
        return self.store.similarity_search(query_embedding, k=k, user_id=user_id, user_role=user_role)


# ---------------------------------------------------------------------------
# BM25 corpus cache (module-level, invalidated when chunk count changes)
# ---------------------------------------------------------------------------
_bm25_cache: tuple[int, BM25Okapi, list[dict]] | None = None


def _ensure_bm25() -> tuple[BM25Okapi, list[dict]]:
    """Return (bm25_index, chunks_list), rebuilding if chunk count changed."""
    global _bm25_cache
    store = VectorStore()
    total = store.count_chunks()

    if _bm25_cache is not None and _bm25_cache[0] == total:
        return _bm25_cache[1], _bm25_cache[2]

    chunks = store.get_all_chunks()
    if not chunks:
        _bm25_cache = (0, None, [])
        return None, chunks
    tokenized_corpus = [list(jieba.cut(c["content"])) for c in chunks]
    index = BM25Okapi(tokenized_corpus)
    _bm25_cache = (total, index, chunks)
    return index, chunks


# ---------------------------------------------------------------------------
# Hybrid Retriever (Vector + BM25 with RRF fusion)
# ---------------------------------------------------------------------------
class HybridRetriever(Retriever):
    """Hybrid retriever combining vector similarity and BM25 keyword search."""

    RRF_CONSTANT = 60

    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5,
                 user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        # Step 1: vector search (permission-filtered inside similarity_search)
        query_embedding = embed_query(query)
        vector_results = self.store.similarity_search(
            query_embedding, k=k * 2, user_id=user_id, user_role=user_role,
        )

        # Step 2: BM25 search (post-filtered by permissions)
        bm25_results = self._bm25_search(query, k=k * 2, user_id=user_id, user_role=user_role)

        # Step 3: RRF fusion
        return self._rrf_merge(vector_results, bm25_results, k=k)

    def _bm25_search(self, query: str, k: int = 10,
                     user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        index, chunks = _ensure_bm25()
        if index is None or not chunks:
            return []

        # Resolve allowed document IDs for non-admin users
        allowed_ids: set[str] | None = None
        if user_role and user_role != "admin" and user_id:
            allowed_ids = self._resolve_allowed_document_ids(user_id)

        query_tokens = list(jieba.cut(query))
        scores = index.get_scores(query_tokens)

        scored = []
        for i, bm25_score in enumerate(scores):
            if bm25_score <= 0:
                continue
            if allowed_ids is not None and chunks[i]["document_id"] not in allowed_ids:
                continue
            scored.append((i, bm25_score))

        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for idx, bm25_score in scored[:k]:
            chunk = chunks[idx]
            results.append({
                "id": chunk["id"],
                "document_id": chunk["document_id"],
                "content": chunk["content"],
                "metadata": chunk["metadata"],
                "bm25_score": round(float(bm25_score), 4),
            })
        return results

    def _resolve_allowed_document_ids(self, user_id: str) -> set[str]:
        """Return document IDs visible to this non-admin user."""
        session = SessionLocal()
        try:
            rows = session.execute(
                text("""
                    SELECT d.id FROM documents d WHERE d.permission = 'public'
                    UNION
                    SELECT dg.document_id FROM document_group dg
                    WHERE dg.group_id IN (
                        SELECT ug.group_id FROM user_group ug WHERE ug.user_id = :uid
                    )
                """),
                {"uid": user_id},
            ).fetchall()
            return {str(row[0]) for row in rows}
        finally:
            session.close()

    def _rrf_merge(self, vector_results: list[dict[str, Any]],
                   bm25_results: list[dict[str, Any]], k: int = 5) -> list[dict[str, Any]]:
        """Merge two ranked lists using Reciprocal Rank Fusion."""
        combined: dict[str, dict] = {}

        for rank, doc in enumerate(vector_results):
            doc_id = doc["id"]
            combined[doc_id] = {
                "rrf": 1.0 / (self.RRF_CONSTANT + rank + 1),
                "content": doc["content"],
                "metadata": doc.get("metadata", {}),
            }

        for rank, doc in enumerate(bm25_results):
            doc_id = doc["id"]
            if doc_id in combined:
                combined[doc_id]["rrf"] += 1.0 / (self.RRF_CONSTANT + rank + 1)
            else:
                combined[doc_id] = {
                    "rrf": 1.0 / (self.RRF_CONSTANT + rank + 1),
                    "content": doc["content"],
                    "metadata": doc.get("metadata", {}),
                }

        sorted_ids = sorted(combined, key=lambda x: combined[x]["rrf"], reverse=True)

        return [
            {
                "id": doc_id,
                "content": combined[doc_id]["content"],
                "metadata": combined[doc_id]["metadata"],
                "score": round(combined[doc_id]["rrf"], 4),
            }
            for doc_id in sorted_ids[:k]
        ]


def rewrite_query(question: str, history: list[dict] | None = None) -> str:
    """Rewrite multi-turn context into a standalone question."""
    if not history:
        return question
    return question
