import logging
import uuid
from uuid import UUID as UUIDType

from app.celery_app import celery_app
from scripts.process_document import process
from app.log import setup_logging

logger = logging.getLogger(__name__)

setup_logging()


@celery_app.task
def process_document(doc_id: str, file_path: str, filename: str):
    """Celery task for document processing (extract → chunk → embed → store)."""
    logger.info("Processing document id=%s filename=%s", doc_id, filename)
    try:
        process(UUIDType(doc_id), file_path, filename)
        logger.info("Document processed successfully id=%s", doc_id)
    except Exception:
        logger.exception("Document processing failed id=%s", doc_id)
        raise


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def parse_drawing_task(self, doc_id: str, file_path: str, filename: str):
    """Parse a drawing PDF: extract title block + BOM table."""
    logger.info("Parsing drawing id=%s filename=%s", doc_id, filename)
    import uuid
    from app.db.drawing_models import Drawing, BOMItem
    from app.drawing.parser import parse_drawing_pdf
    from app.drawing.matcher import match_drawing_number
    from app.db.models import SessionLocal

    session = SessionLocal()
    try:
        dwg = session.query(Drawing).filter(Drawing.id == uuid.UUID(doc_id)).first()
        if not dwg:
            logger.warning("Drawing not found id=%s", doc_id)
            return

        metadata, bom_rows = parse_drawing_pdf(file_path)

        dwg.drawing_number = metadata["drawing_number"]
        dwg.drawing_name = metadata["drawing_name"]
        dwg.material_code = metadata.get("material_code", "")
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
        bom_count = len(bom_rows) if bom_rows else 0
        logger.info("Drawing parsed id=%s bom_items=%d page_count=%d", doc_id, bom_count, metadata.get("page_count", 0))
    except Exception as exc:
        logger.exception("Drawing parsing failed id=%s", doc_id)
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
    logger.info("Parsing Excel BOM filename=%s", filename)
    from io import BytesIO
    from app.drawing.excel_parser import parse_excel_bom
    from app.drawing.matcher import match_bom_items_to_drawings
    from app.db.drawing_models import Drawing
    from app.db.models import SessionLocal

    bom_entries = parse_excel_bom(BytesIO(file_content))
    if not bom_entries:
        logger.warning("No BOM data found in Excel filename=%s", filename)
        return {"total": 0, "matched": 0, "unmatched": 0}

    session = SessionLocal()
    try:
        drawings = session.query(Drawing).all()
        matched = match_bom_items_to_drawings(bom_entries, drawings)
    finally:
        session.close()

    total = len(matched)
    matched_count = sum(1 for _, d in matched if d is not None)
    unmatched_count = sum(1 for _, d in matched if d is None)
    logger.info("Excel BOM parsed filename=%s total=%d matched=%d unmatched=%d", filename, total, matched_count, unmatched_count)

    return {
        "total": total,
        "matched": matched_count,
        "unmatched": unmatched_count,
    }
