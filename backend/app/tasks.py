from app.celery_app import celery_app
from scripts.process_document import process


@celery_app.task
def process_document(doc_id: str, file_path: str, filename: str):
    """Celery task for document processing (extract → chunk → embed → store)."""
    import uuid
    process(uuid.UUID(doc_id), file_path, filename)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def parse_drawing_task(self, doc_id: str, file_path: str, filename: str):
    """Parse a drawing PDF: extract title block + BOM table."""
    import uuid
    from app.db.drawing_models import Drawing, BOMItem
    from app.drawing.parser import parse_drawing_pdf
    from app.drawing.matcher import match_drawing_number
    from app.db.models import SessionLocal

    session = SessionLocal()
    try:
        dwg = session.query(Drawing).filter(Drawing.id == uuid.UUID(doc_id)).first()
        if not dwg:
            return

        metadata, bom_rows = parse_drawing_pdf(file_path)

        dwg.drawing_number = metadata["drawing_number"]
        dwg.drawing_name = metadata["drawing_name"]
        dwg.page_count = metadata["page_count"]
        dwg.has_bom = len(bom_rows) > 0

        if bom_rows:
            existing = session.query(Drawing).filter(
                Drawing.id != dwg.id
            ).all()

            for i, row in enumerate(bom_rows):
                child_id = None
                for existing_dwg in existing:
                    pn = row.get("part_number", "")
                    if pn and match_drawing_number(pn, existing_dwg.drawing_number or existing_dwg.filename):
                        child_id = existing_dwg.id
                        break

                try:
                    qty = int(row.get("quantity", 1))
                except (ValueError, TypeError):
                    qty = 1

                item = BOMItem(
                    drawing_id=dwg.id,
                    child_drawing_id=child_id,
                    item_no=i + 1,
                    part_number=row.get("part_number", ""),
                    part_name=row.get("part_name", ""),
                    quantity=qty,
                    material=row.get("material", ""),
                    remark=row.get("remark", ""),
                    level=0,
                )
                session.add(item)

        dwg.status = "parsed"
        session.commit()
    except Exception as exc:
        try:
            s2 = SessionLocal()
            d = s2.query(Drawing).filter(Drawing.id == uuid.UUID(doc_id)).first()
            if d:
                d.status = "failed"
                s2.commit()
            s2.close()
        except Exception:
            pass
        raise self.retry(exc=exc)
    finally:
        session.close()


@celery_app.task
def parse_excel_bom_task(file_content: bytes, filename: str):
    from io import BytesIO
    from app.drawing.excel_parser import parse_excel_bom
    from app.drawing.matcher import match_bom_items_to_drawings
    from app.db.drawing_models import Drawing
    from app.db.models import SessionLocal

    bom_entries = parse_excel_bom(BytesIO(file_content))
    if not bom_entries:
        return {"total": 0, "matched": 0, "unmatched": 0}

    session = SessionLocal()
    try:
        drawings = session.query(Drawing).all()
        matched = match_bom_items_to_drawings(bom_entries, drawings)
    finally:
        session.close()

    return {
        "total": len(matched),
        "matched": sum(1 for _, d in matched if d is not None),
        "unmatched": sum(1 for _, d in matched if d is None),
    }
