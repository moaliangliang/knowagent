import asyncio
import os
import uuid

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from app.auth.deps import optional_auth
from app.config import settings
from app.db.drawing_models import Drawing, BOMItem
from app.db.session import get_db
from app.tasks import parse_drawing_task

router = APIRouter()

MAX_SIZE = settings.max_upload_size_mb * 1024 * 1024


class BOMItemGenerate(BaseModel):
    item_no: int | str = ""
    part_number: str = ""
    part_name: str = ""
    quantity: int | str = ""
    material: str = ""
    remark: str = ""


class GenerateDrawingRequest(BaseModel):
    drawing_number: str
    drawing_name: str
    material: str = ""
    scale: str = "1:1"
    weight: str = ""
    sheet_total: str = ""
    sheet_number: str = ""
    drafter: str = ""
    reviewer: str = ""
    date: str = ""
    review_date: str = ""
    company_name: str = ""
    bom_items: list[BOMItemGenerate] = []


@router.post("/drawings/generate")
async def generate_drawing(
    req: GenerateDrawingRequest,
    _user: dict | None = Depends(optional_auth),
):
    """Generate a PDF engineering drawing with title block and BOM table."""
    from app.drawing.generator import generate_drawing_pdf

    pdf_bytes = generate_drawing_pdf(
        drawing_data=req.model_dump(),
        bom_items=[b.model_dump() for b in req.bom_items],
    )
    filename = f"{req.drawing_number or 'drawing'}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/drawings/{drawing_id}/generate-pdf")
async def generate_drawing_pdf_from_db(
    drawing_id: str,
    _user: dict | None = Depends(optional_auth),
):
    """Generate a PDF from an existing drawing record and its BOM data."""
    from app.drawing.generator import generate_drawing_pdf

    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")

        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == drawing_id)
            .order_by(BOMItem.item_no)
            .all()
        )

        drawing_data = {
            "drawing_number": d.drawing_number,
            "drawing_name": d.drawing_name,
            "material": d.material_code or "",
            "scale": "1:1",  # not stored in DB, use default
            "weight": "",
            "sheet_total": "",
            "sheet_number": "",
            "drafter": "",
            "reviewer": "",
            "date": "",
            "review_date": "",
            "company_name": "",
        }

        bom_items = [
            {
                "item_no": item.item_no,
                "part_number": item.part_number,
                "part_name": item.part_name,
                "quantity": item.quantity,
                "material": item.material,
                "remark": item.remark,
            }
            for item in items
        ]

        pdf_bytes = generate_drawing_pdf(drawing_data, bom_items)
        filename = f"{d.drawing_number or 'drawing'}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        session.close()


def _get_db():
    from app.db.models import SessionLocal
    return SessionLocal()


def _drawing_to_dict(d):
    return {
        "id": str(d.id),
        "filename": d.filename,
        "drawing_number": d.drawing_number,
        "drawing_name": d.drawing_name,
        "has_bom": d.has_bom,
        "page_count": d.page_count,
        "status": d.status,
        "folder_path": d.folder_path,
        "source": d.source or "",
        "version_info": d.version_info or "",
        "description": d.description or "",
        "wc_id": d.wc_id or "",
        "material_code": d.material_code or "",
        "created_at": d.created_at.isoformat() if d.created_at else "",
        "updated_at": d.updated_at.isoformat() if d.updated_at else "",
    }


@router.post("/drawings/upload")
async def upload_drawing(
    file: UploadFile = File(...),
    folder: str = Query("", description="Subfolder within uploads/drawings"),
    _user: dict | None = Depends(optional_auth),
):
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large (max {settings.max_upload_size_mb}MB)",
        )

    upload_path = os.path.join(settings.upload_dir, "drawings")
    file_dir = os.path.join(upload_path, folder) if folder else upload_path
    os.makedirs(file_dir, exist_ok=True)
    file_path = os.path.join(file_dir, file.filename)

    # Save file to disk
    with open(file_path, "wb") as f:
        f.write(content)

    session = _get_db()
    try:
        dwg = Drawing(filename=file.filename, file_path=file_path, folder_path=folder, status="parsing")
        session.add(dwg)
        session.commit()
        doc_id = str(dwg.id)
    finally:
        session.close()

    parse_drawing_task.delay(doc_id, file_path, file.filename)
    return {"id": doc_id, "filename": file.filename, "status": "parsing"}


@router.post("/drawings/bom/upload")
async def upload_bom(
    file: UploadFile = File(...),
    _user: dict | None = Depends(optional_auth),
):
    from io import BytesIO
    from app.drawing.excel_parser import parse_excel_bom
    from app.drawing.matcher import match_bom_items_to_drawings

    content = await file.read()
    bom_entries = parse_excel_bom(BytesIO(content))
    if not bom_entries:
        raise HTTPException(status_code=400, detail="No BOM data found in file")

    session = _get_db()
    try:
        drawings = session.query(Drawing).all()
        matched = match_bom_items_to_drawings(bom_entries, drawings)
    finally:
        session.close()

    return {
        "total_items": len(matched),
        "matched": sum(1 for _, d in matched if d is not None),
        "unmatched": sum(1 for _, d in matched if d is None),
        "items": [
            {
                "part_number": entry["part_number"],
                "part_name": entry.get("part_name", ""),
                "quantity": entry.get("quantity", 1),
                "matched_drawing_id": str(d.id) if d else None,
                "matched_filename": d.filename if d else None,
            }
            for entry, d in matched
        ],
    }


@router.get("/drawings")
async def list_drawings(
    skip: int = 0,
    limit: int = 50,
    folder: str = Query("", description="Filter by folder path"),
    search: str = Query("", description="Fuzzy search by drawing_number or drawing_name"),
    _user: dict | None = Depends(optional_auth),
):
    session = _get_db()
    try:
        query = session.query(Drawing)
        if folder:
            query = query.filter(Drawing.folder_path == folder)
        if search:
            # trigram ILIKE 模糊匹配（同时搜图号和图名）
            query = query.filter(
                sa_text(
                    "drawing_number ILIKE :q OR drawing_name ILIKE :q"
                )
            ).params(q=f"%{search}%")
        dwgs = (
            query
            .order_by(Drawing.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return [_drawing_to_dict(d) for d in dwgs]
    finally:
        session.close()


@router.get("/drawings/folders")
async def list_drawing_folders(
    _user: dict | None = Depends(optional_auth),
):
    upload_path = os.path.join(settings.upload_dir, "drawings")
    if not os.path.exists(upload_path):
        return {"folders": []}
    folders = sorted(
        d for d in os.listdir(upload_path)
        if os.path.isdir(os.path.join(upload_path, d))
    )
    return {"folders": folders}


@router.post("/drawings/folders")
async def create_drawing_folder(
    body: dict,
    _user: dict | None = Depends(optional_auth),
):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Folder name is required")
    folder_path = os.path.join(settings.upload_dir, "drawings", name)
    os.makedirs(folder_path, exist_ok=True)
    return {"folder": name}


@router.get("/drawings/{drawing_id}")
async def get_drawing(
    drawing_id: str,
    _user: dict | None = Depends(optional_auth),
):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        return _drawing_to_dict(d)
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom")
async def get_bom(
    drawing_id: str,
    _user: dict | None = Depends(optional_auth),
):
    session = _get_db()
    try:
        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == drawing_id)
            .order_by(BOMItem.item_no)
            .all()
        )
        return [_bom_to_out(session, item) for item in items]
    finally:
        session.close()


def _get_bom_tree_sync(drawing_id: str, depth: int = 0, max_depth: int = 10) -> list:
    if depth >= max_depth:
        return []

    session = _get_db()
    try:
        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == drawing_id)
            .order_by(BOMItem.item_no)
            .all()
        )

        result = []
        for item in items:
            node = _bom_to_out(session, item)
            if item.child_drawing_id:
                child = (
                    session.query(Drawing)
                    .filter(Drawing.id == item.child_drawing_id)
                    .first()
                )
                if child and child.has_bom and child.status == "parsed":
                    children = _get_bom_tree_sync(
                        str(item.child_drawing_id), depth + 1, max_depth
                    )
                    node["children"] = children
            result.append(node)
        return result
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom/tree")
async def get_bom_tree(
    drawing_id: str,
    depth: int = 0,
    max_depth: int = 10,
    _user: dict | None = Depends(optional_auth),
):
    return await asyncio.to_thread(_get_bom_tree_sync, drawing_id, depth, max_depth)


def _bom_to_out(session, item: BOMItem) -> dict:
    child_id = str(item.child_drawing_id) if item.child_drawing_id else None
    return {
        "id": str(item.id),
        "drawing_id": str(item.drawing_id),
        "child_drawing_id": child_id,
        "item_no": item.item_no,
        "part_number": item.part_number,
        "part_name": item.part_name,
        "quantity": item.quantity,
        "material": item.material,
        "remark": item.remark,
        "level": item.level,
        "has_child_drawing": child_id is not None,
        "children": [],
    }


@router.post("/drawings/scan")
async def scan_drawings(
    _user: dict | None = Depends(optional_auth),
):
    os.makedirs(os.path.join(settings.upload_dir, "drawings"), exist_ok=True)
    session = _get_db()
    try:
        existing = {d.filename for d in session.query(Drawing).all()}
    finally:
        session.close()

    drawings_dir = os.path.join(settings.upload_dir, "drawings")
    count = 0
    for fname in os.listdir(drawings_dir):
        if fname.lower().endswith(".pdf") and fname not in existing:
            file_path = os.path.join(drawings_dir, fname)
            session2 = _get_db()
            try:
                dwg = Drawing(filename=fname, file_path=file_path, status="parsing")
                session2.add(dwg)
                session2.commit()
                doc_id = str(dwg.id)
            finally:
                session2.close()
            parse_drawing_task.delay(doc_id, file_path, fname)
            count += 1

    return {"scanned": count, "message": f"Queued {count} drawings for parsing"}


@router.delete("/drawings/{drawing_id}")
async def delete_drawing(
    drawing_id: str,
    _user: dict | None = Depends(optional_auth),
):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        # Remove references from parent BOM items
        session.query(BOMItem).filter(
            BOMItem.child_drawing_id == drawing_id
        ).update({"child_drawing_id": None})
        # Delete BOM items owned by this drawing
        session.query(BOMItem).filter(BOMItem.drawing_id == drawing_id).delete()
        session.delete(d)
        session.commit()
        return {"status": "deleted"}
    finally:
        session.close()
