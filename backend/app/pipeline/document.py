import os
import uuid

import fitz  # PyMuPDF
import markdown as md_lib
from bs4 import BeautifulSoup
from docx import Document as DocxDocument

from app.db.models import Document, SessionLocal
from app.rag.chunker import chunk_document
from app.rag.embedding import embed_passages
from app.db.vector_store import VectorStore


def extract_text_from_pdf(path: str) -> str:
    doc = fitz.open(path)
    return "\n".join([page.get_text() for page in doc])


def extract_text_from_docx(path: str) -> str:
    doc = DocxDocument(path)
    return "\n".join([p.text for p in doc.paragraphs if p.text])


def extract_text_from_markdown(path: str) -> str:
    with open(path, "r") as f:
        return f.read()


def extract_text_from_html(path: str) -> str:
    with open(path, "r") as f:
        soup = BeautifulSoup(f.read(), "html.parser")
        return soup.get_text()


EXTRACTORS = {
    ".pdf": extract_text_from_pdf,
    ".docx": extract_text_from_docx,
    ".md": extract_text_from_markdown,
    ".txt": extract_text_from_markdown,
    ".html": extract_text_from_html,
    ".htm": extract_text_from_html,
}


def process_document(doc_id: uuid.UUID, file_path: str, filename: str):
    """Main pipeline: extract -> chunk -> embed -> store."""
    session = SessionLocal()
    try:
        doc = session.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return

        doc.status = "processing"
        session.commit()

        ext = os.path.splitext(filename)[1].lower()
        extractor = EXTRACTORS.get(ext)
        if not extractor:
            doc.status = "failed"
            session.commit()
            return

        text = extractor(file_path)
        fmt = "markdown" if ext in (".md", ".txt") else "text"
        chunks = chunk_document(text, source=filename, format=fmt)

        # Batch embed
        contents = [c["content"] for c in chunks]
        embeddings = embed_passages(contents)

        # Store vectors
        store = VectorStore()
        for chunk, embedding in zip(chunks, embeddings):
            chunk_id = uuid.uuid4()
            store.insert_chunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                content=chunk["content"],
                metadata=chunk["metadata"],
                embedding=embedding,
            )

        doc.status = "ready"
        session.commit()
    except Exception as e:
        doc.status = "failed"
        session.commit()
        raise e
    finally:
        session.close()
