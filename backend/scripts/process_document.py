"""
Subprocess worker for document processing.
Runs in a separate process so ONNX/fastembed memory doesn't affect the main server.
Usage: python -m scripts.process_document <doc_id> <file_path> <filename>
"""
import logging
import os
import sys
import uuid

os.environ["ORT_DISABLE_MEMORY_ARENA"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.log import setup_logging
from app.config import settings
from app.rag.embedding import embed_passages
from app.pipeline.document import extract_text_from_pdf, extract_text_from_docx, extract_text_from_markdown, extract_text_from_html
from app.rag.chunker import chunk_document
from app.db.vector_store import VectorStore
from app.db.models import Document, SessionLocal

setup_logging()
logger = logging.getLogger(__name__)

BATCH_SIZE = 20

EXTRACTORS = {
    ".pdf": extract_text_from_pdf,
    ".docx": extract_text_from_docx,
    ".md": extract_text_from_markdown,
    ".txt": extract_text_from_markdown,
    ".html": extract_text_from_html,
    ".htm": extract_text_from_html,
}


def process(doc_id: uuid.UUID, file_path: str, filename: str):
    session = SessionLocal()
    try:
        doc = session.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            logger.warning("Document not found id=%s", doc_id)
            return

        doc.status = "processing"
        session.commit()
        logger.info("Processing document id=%s filename=%s", doc_id, filename)

        ext = os.path.splitext(filename)[1].lower()
        extractor = EXTRACTORS.get(ext)
        if not extractor:
            logger.warning("Unsupported file type id=%s ext=%s", doc_id, ext)
            doc.status = "failed"
            session.commit()
            return

        text = extractor(file_path)
        fmt = "markdown" if ext in (".md", ".txt") else "text"
        chunks = chunk_document(text, source=filename, format=fmt)
        logger.info("Document extracted id=%s chunks=%d", doc_id, len(chunks))

        store = VectorStore()

        # Stream: embed batch → insert batch → discard → repeat
        total_batches = (len(chunks) + BATCH_SIZE - 1) // BATCH_SIZE
        for i in range(0, len(chunks), BATCH_SIZE):
            batch_num = i // BATCH_SIZE + 1
            batch = chunks[i : i + BATCH_SIZE]
            contents = [c["content"] for c in batch]
            embeddings = embed_passages(contents)

            for chunk, embedding in zip(batch, embeddings):
                content = chunk["content"].replace("\x00", "")
                store.insert_chunk(
                    chunk_id=uuid.uuid4(),
                    document_id=doc_id,
                    content=content,
                    metadata=chunk["metadata"],
                    embedding=embedding,
                )
            logger.debug("Embedded batch %d/%d id=%s", batch_num, total_batches, doc_id)
            # embeddings and contents are garbage collected after each batch

        doc.status = "ready"
        session.commit()
        logger.info("Document ready id=%s filename=%s chunks=%d", doc_id, filename, len(chunks))

        # Notify via WeCom if this is a regulation document
        try:
            from app.wecom.notifier import notify_new_document
            notify_new_document(filename, settings.platform_url)
        except Exception:
            pass
    except Exception as e:
        try:
            doc.status = "failed"
            session.commit()
        except Exception:
            pass
        raise e
    finally:
        session.close()


if __name__ == "__main__":
    doc_id = uuid.UUID(sys.argv[1])
    file_path = sys.argv[2]
    filename = sys.argv[3]
    process(doc_id, file_path, filename)
