import json
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

from app.db.models import SessionLocal, engine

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
            session.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_chunk_vectors_embedding "
                "ON chunk_vectors USING ivfflat (embedding vector_cosine_ops) "
                "WITH (lists = 100)"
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

    def similarity_search(self, query_embedding: list[float], k: int = 5) -> list[dict[str, Any]]:
        session = SessionLocal()
        try:
            results = (
                session.query(ChunkVector)
                .order_by(ChunkVector.embedding.cosine_distance(query_embedding))
                .limit(k)
                .all()
            )
            return [
                {
                    "id": str(r.id),
                    "content": r.content,
                    "metadata": json.loads(r.meta),
                    "score": 1.0,  # placeholder, compute if needed
                }
                for r in results
            ]
        finally:
            session.close()
