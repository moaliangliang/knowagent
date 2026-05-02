import os
import uuid

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.config import settings
from app.db.models import Document, SessionLocal
from app.tasks import process_document

router = APIRouter()

MAX_SIZE = settings.max_upload_size_mb * 1024 * 1024


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large (max {settings.max_upload_size_mb}MB)",
        )

    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, file.filename)

    with open(file_path, "wb") as f:
        f.write(content)

    session = SessionLocal()
    try:
        doc = Document(filename=file.filename)
        session.add(doc)
        session.commit()
        doc_id = str(doc.id)
    finally:
        session.close()

    # Enqueue Celery task for background processing
    process_document.delay(doc_id, file_path, file.filename)

    return {"id": doc_id, "filename": file.filename, "status": "processing"}


@router.get("/documents")
async def list_documents():
    session = SessionLocal()
    try:
        docs = session.query(Document).order_by(Document.created_at.desc()).all()
        return [
            {
                "id": str(d.id),
                "filename": d.filename,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ]
    finally:
        session.close()
