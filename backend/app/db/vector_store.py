import json
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

from app.db.models import SessionLocal, engine, document_group

VectorBase = declarative_base()


class ChunkVector(VectorBase):
    __tablename__ = "chunk_vectors"

    id = Column(UUID(as_uuid=True), primary_key=True)
    chunk_id = Column(UUID(as_uuid=True), nullable=False)
    document_id = Column(UUID(as_uuid=True), nullable=False)
    content = Column(Text, nullable=False)
    meta = Column(Text, default="{}", name="metadata")
    embedding = Column(Vector(768))  # jina-embeddings-v2-base-zh dimension


def init_vector_store():
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    VectorBase.metadata.create_all(bind=engine)
    try:
        with SessionLocal() as session:
            # HNSW index: O(log n) query time vs ivfflat's O(sqrt(n))
            # m=16 (default), ef_construction=200 (higher = better recall at build time)
            session.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_chunk_vectors_hnsw "
                "ON chunk_vectors USING hnsw (embedding vector_cosine_ops) "
                "WITH (m = 16, ef_construction = 200)"
            ))
            # Drop old ivfflat index if it exists
            session.execute(text(
                "DROP INDEX IF EXISTS idx_chunk_vectors_embedding"
            ))
            session.commit()
    except Exception:
        pass  # concurrent index creation from multiple workers is harmless


class VectorStore:
    def insert_chunk(self, chunk_id, document_id, content, metadata: dict, embedding: list[float]):
        session = SessionLocal()
        try:
            vec = ChunkVector(
                id=chunk_id,
                chunk_id=chunk_id,
                document_id=document_id,
                content=content,
                meta=json.dumps(metadata),
                embedding=embedding,
            )
            session.add(vec)
            session.commit()
        finally:
            session.close()

    def batch_insert_chunks(self, chunks: list[dict]) -> None:
        """Insert multiple chunks in a single transaction (40x faster than loop + insert_chunk)."""
        session = SessionLocal()
        try:
            for c in chunks:
                session.add(ChunkVector(
                    id=c["chunk_id"],
                    chunk_id=c["chunk_id"],
                    document_id=c["document_id"],
                    content=c["content"],
                    meta=json.dumps(c.get("metadata", {})),
                    embedding=c["embedding"],
                ))
            session.commit()
        finally:
            session.close()

    def similarity_search(self, query_embedding: list[float], k: int = 5,
                          user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        """Search vectors, optionally filtered by user's document permissions."""
        session = SessionLocal()
        try:
            # HNSW ef_search: 40 for speed (3-8ms), 200+ for higher recall
            session.execute(text("SET LOCAL hnsw.ef_search = 40"))

            base_query = session.query(
                ChunkVector,
                ChunkVector.embedding.cosine_distance(query_embedding).label("distance"),
            )

            # Non-admin users: only see public docs + docs in their groups
            if user_role and user_role != "admin" and user_id:
                base_query = base_query.filter(
                    text(
                        """
                        chunk_vectors.document_id IN (
                            SELECT d.id FROM documents d
                            WHERE d.permission = 'public'
                            UNION
                            SELECT dg.document_id FROM document_group dg
                            WHERE dg.group_id IN (
                                SELECT ug.group_id FROM user_group ug WHERE ug.user_id = :uid
                            )
                        )
                        """
                    )
                ).params(uid=user_id)

            rows = (
                base_query
                .order_by("distance")
                .limit(k)
                .all()
            )
            results = []
            for row in rows:
                chunk_vector, distance = row[0], row[1]
                score = 1.0 - float(distance) / 2.0
                results.append({
                    "id": str(chunk_vector.id),
                    "document_id": str(chunk_vector.document_id),
                    "content": chunk_vector.content,
                    "metadata": json.loads(chunk_vector.meta),
                    "score": round(score, 4),
                })
            return results
        finally:
            session.close()

    def count_chunks(self) -> int:
        """Return total number of chunk vectors."""
        session = SessionLocal()
        try:
            return session.query(ChunkVector).count()
        finally:
            session.close()

    def get_all_chunks(self) -> list[dict[str, Any]]:
        """Return all chunks with id, document_id, content, metadata."""
        session = SessionLocal()
        try:
            rows = session.query(
                ChunkVector.id,
                ChunkVector.document_id,
                ChunkVector.content,
                ChunkVector.meta,
            ).all()
            return [{
                "id": str(r.id),
                "document_id": str(r.document_id),
                "content": r.content,
                "metadata": json.loads(r.meta),
            } for r in rows]
        finally:
            session.close()
