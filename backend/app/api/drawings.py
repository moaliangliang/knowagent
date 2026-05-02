import os
import uuid

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.config import settings
from app.db.drawing_models import Drawing, BOMItem
from app.tasks import parse_drawing_task

router = APIRouter()


def _get_db():
    from app.db.models import SessionLocal
    return SessionLocal()


@router.post("/drawings/upload")
async def upload_drawing(file: UploadFile = File(...)):
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, file.filename)
    with open(file_path, "wb") as f:
        f.write(await file.read())

    session = _get_db()
    try:
        dwg = Drawing(filename=file.filename, file_path=file_path, status="parsing")
        session.add(dwg)
        session.commit()
        doc_id = str(dwg.id)
    finally:
        session.close()

    parse_drawing_task.delay(doc_id, file_path, file.filename)
    return {"id": doc_id, "filename": file.filename, "status": "parsing"}


@router.post("/drawings/bom/upload")
async def upload_bom(file: UploadFile = File(...)):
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
async def list_drawings():
    session = _get_db()
    try:
        dwgs = session.query(Drawing).order_by(Drawing.created_at.desc()).all()
        return [
            {
                "id": str(d.id),
                "filename": d.filename,
                "drawing_number": d.drawing_number,
                "drawing_name": d.drawing_name,
                "has_bom": d.has_bom,
                "page_count": d.page_count,
                "status": d.status,
                "created_at": d.created_at.isoformat() if d.created_at else "",
            }
            for d in dwgs
        ]
    finally:
        session.close()


@router.get("/drawings/{drawing_id}")
async def get_drawing(drawing_id: str):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        return {
            "id": str(d.id),
            "filename": d.filename,
            "drawing_number": d.drawing_number,
            "drawing_name": d.drawing_name,
            "has_bom": d.has_bom,
            "page_count": d.page_count,
            "status": d.status,
            "created_at": d.created_at.isoformat() if d.created_at else "",
        }
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom")
async def get_bom(drawing_id: str):
    session = _get_db()
    try:
        items = session.query(BOMItem).filter(
            BOMItem.drawing_id == drawing_id
        ).order_by(BOMItem.item_no).all()
        return [_bom_to_out(session, item) for item in items]
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom/tree")
async def get_bom_tree(drawing_id: str, depth: int = 0, max_depth: int = 10):
    if depth >= max_depth:
        return []

    session = _get_db()
    try:
        items = session.query(BOMItem).filter(
            BOMItem.drawing_id == drawing_id
        ).order_by(BOMItem.item_no).all()

        result = []
        for item in items:
            node = _bom_to_out(session, item)
            if item.child_drawing_id:
                child = session.query(Drawing).filter(
                    Drawing.id == item.child_drawing_id
                ).first()
                if child and child.has_bom and child.status == "parsed":
                    children = await get_bom_tree(
                        str(item.child_drawing_id), depth + 1, max_depth
                    )
                    node["children"] = children
            result.append(node)
        return result
    finally:
        session.close()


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
async def scan_drawings():
    os.makedirs(settings.upload_dir, exist_ok=True)
    session = _get_db()
    try:
        existing = {d.filename for d in session.query(Drawing).all()}
    finally:
        session.close()

    count = 0
    for fname in os.listdir(settings.upload_dir):
        if fname.lower().endswith(".pdf") and fname not in existing:
            file_path = os.path.join(settings.upload_dir, fname)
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
async def delete_drawing(drawing_id: str):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        session.query(BOMItem).filter(BOMItem.drawing_id == drawing_id).delete()
        session.delete(d)
        session.commit()
        return {"status": "deleted"}
    finally:
        session.close()
