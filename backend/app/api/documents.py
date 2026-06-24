import os
import uuid

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.deps import require_auth, require_admin
from app.config import settings
from app.db.models import Document, document_group
from app.db.session import get_db
from app.db.vector_store import ChunkVector
from app.tasks import process_document

router = APIRouter()

MAX_SIZE = settings.max_upload_size_mb * 1024 * 1024


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    permission: str = Query("public", description="public or group"),
    group_ids: str = Query("", description="Comma-separated group IDs for group permission"),
    folder: str = Query("", description="Subfolder within uploads/documents"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    # Check for duplicate filename in the same folder
    existing = db.query(Document).filter(
        Document.filename == file.filename,
        Document.folder_path == folder,
    ).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"文件 '{file.filename}' 已上传",
        )

    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large (max {settings.max_upload_size_mb}MB)",
        )

    if permission not in ("public", "group"):
        raise HTTPException(status_code=400, detail="permission must be 'public' or 'group'")

    upload_path = os.path.join(settings.upload_dir, "documents")
    file_dir = os.path.join(upload_path, folder) if folder else upload_path
    os.makedirs(file_dir, exist_ok=True)
    file_path = os.path.join(file_dir, file.filename)

    with open(file_path, "wb") as f:
        f.write(content)

    doc = Document(filename=file.filename, permission=permission, folder_path=folder)
    db.add(doc)
    db.flush()

    # Assign groups for group-permission documents
    if permission == "group" and group_ids:
        for gid in group_ids.split(","):
            gid = gid.strip()
            if gid:
                db.execute(
                    document_group.insert().values(document_id=doc.id, group_id=gid)
                )

    db.commit()
    doc_id = str(doc.id)

    process_document.delay(doc_id, file_path, file.filename)
    return {"id": doc_id, "filename": file.filename, "status": "processing", "permission": permission, "folder_path": folder}


@router.get("/documents/folders")
async def list_document_folders(
    _user: dict = Depends(require_auth),
):
    upload_path = os.path.join(settings.upload_dir, "documents")
    if not os.path.exists(upload_path):
        return {"folders": []}
    folders = sorted(
        d for d in os.listdir(upload_path)
        if os.path.isdir(os.path.join(upload_path, d))
    )
    return {"folders": folders}


@router.post("/documents/folders")
async def create_document_folder(
    body: dict,
    _user: dict = Depends(require_auth),
):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Folder name is required")
    folder_path = os.path.join(settings.upload_dir, "documents", name)
    os.makedirs(folder_path, exist_ok=True)
    return {"folder": name}


@router.get("/documents")
async def list_documents(
    skip: int = 0,
    limit: int = 50,
    folder: str = Query("", description="Filter by folder path"),
    search: str = Query("", description="Fuzzy search by filename"),
    db: Session = Depends(get_db),
    user: dict = Depends(require_auth),
):
    query = db.query(Document)
    if folder:
        query = query.filter(Document.folder_path == folder)
    if search:
        query = query.filter(
            text("documents.filename ILIKE :q")
        ).params(q=f"%{search}%")

    # Non-admin: filter by permission
    if user.get("role") != "admin":
        query = query.filter(
            text(
                """
                documents.id IN (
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
        ).params(uid=user["sub"])

    docs = (
        query
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Get group_ids for each document
    doc_group_map = {}
    if docs:
        rows = db.execute(
            text("SELECT document_id, group_id FROM document_group WHERE document_id IN :ids"),
            {"ids": tuple(str(d.id) for d in docs)},
        ).fetchall()
        for row in rows:
            doc_group_map.setdefault(str(row[0]), []).append(str(row[1]))

    return [
        {
            "id": str(d.id),
            "filename": d.filename,
            "status": d.status,
            "permission": d.permission,
            "folder_path": d.folder_path,
            "group_ids": doc_group_map.get(str(d.id), []),
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    db.query(ChunkVector).filter(ChunkVector.document_id == doc_id).delete()
    db.execute(document_group.delete().where(document_group.c.document_id == doc.id))
    db.delete(doc)
    db.commit()

    file_path = os.path.join(settings.upload_dir, "documents", doc.folder_path or "", doc.filename)
    if os.path.exists(file_path):
        os.remove(file_path)

    return {"status": "deleted", "filename": doc.filename}


@router.post("/documents/{doc_id}/reprocess")
async def reprocess_document(
    doc_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = os.path.join(settings.upload_dir, "documents", doc.filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")

    db.query(ChunkVector).filter(ChunkVector.document_id == doc_id).delete()
    doc.status = "pending"
    db.commit()

    process_document.delay(doc_id, file_path, doc.filename)
    return {"status": "queued", "filename": doc.filename}
