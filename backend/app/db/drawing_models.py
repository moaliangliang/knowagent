import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Integer, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Drawing(Base):
    __tablename__ = "drawings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), default="")
    drawing_number = Column(String(100), default="", nullable=False)
    drawing_name = Column(String(255), default="", nullable=False)
    file_path = Column(String(500), default="")
    has_bom = Column(Boolean, default=False)
    page_count = Column(Integer, default=0)
    folder_path = Column(String(255), default="", nullable=False)
    status = Column(String(20), default="parsing")  # parsing, parsed, no_file, failed, synced
    source = Column(String(20), default="")  # ""(本地上传), windchill
    version_info = Column(String(100), default="")
    description = Column(String(500), default="")
    wc_id = Column(String(100), default="")  # Windchill 内部 ID，用于关联更新
    material_code = Column(String(100), default="", nullable=False)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))


class BOMItem(Base):
    __tablename__ = "bom_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    drawing_id = Column(UUID(as_uuid=True), nullable=False)
    child_drawing_id = Column(UUID(as_uuid=True), nullable=True)
    item_no = Column(Integer, default=0)
    part_number = Column(String(100), default="", nullable=False)
    part_name = Column(String(255), default="", nullable=False)
    quantity = Column(Integer, default=1)
    material = Column(String(100), default="")
    remark = Column(String(255), default="")
    level = Column(Integer, default=0)


def init_drawing_db(engine=None):
    from app.db.models import engine as default_engine
    from sqlalchemy import text as sa_text
    eng = engine or default_engine
    Base.metadata.create_all(bind=eng)
    # 确保 pg_trgm 扩展已安装（用于 trigram 模糊搜索索引）
    with eng.connect() as conn:
        conn.execute(sa_text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.commit()
    _ensure_drawing_indexes(eng)


def _ensure_drawing_indexes(engine):
    """Create indexes for drawing/BOM query patterns."""
    from sqlalchemy import text as sa_text
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_drawings_folder_path ON drawings(folder_path)",
        "CREATE INDEX IF NOT EXISTS idx_drawings_status ON drawings(status)",
        "CREATE INDEX IF NOT EXISTS idx_bom_items_drawing_id ON bom_items(drawing_id)",
        "CREATE INDEX IF NOT EXISTS idx_bom_items_child_drawing_id ON bom_items(child_drawing_id)",
        # B-tree indexes for exact/prefix drawing_number/drawing_name lookups
        "CREATE INDEX IF NOT EXISTS idx_drawings_number ON drawings(drawing_number)",
        "CREATE INDEX IF NOT EXISTS idx_drawings_name ON drawings(drawing_name)",
        # Trigram GIN indexes for ILIKE/模糊搜索 (需要 pg_trgm 扩展)
        "CREATE INDEX IF NOT EXISTS idx_drawings_number_trgm ON drawings USING gin (drawing_number gin_trgm_ops)",
        "CREATE INDEX IF NOT EXISTS idx_drawings_name_trgm ON drawings USING gin (drawing_name gin_trgm_ops)",
        # B-tree index for BOM part_number lookups
        "CREATE INDEX IF NOT EXISTS idx_bom_items_part_number ON bom_items(part_number)",
    ]
    with engine.connect() as conn:
        for idx in indexes:
            try:
                conn.execute(sa_text(idx))
            except Exception:
                pass
        conn.commit()


def migrate_drawing_db(engine=None):
    """迁移 drawings 表，添加 Windchill 集成所需的新列。

    使用原始 SQL 在已有表上安全地 ADD COLUMN IF NOT EXISTS。
    """
    from app.db.models import engine as default_engine
    eng = engine or default_engine

    new_columns = [
        ("source", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("version_info", "VARCHAR(100) NOT NULL DEFAULT ''"),
        ("description", "VARCHAR(500) NOT NULL DEFAULT ''"),
        ("wc_id", "VARCHAR(100) NOT NULL DEFAULT ''"),
        ("material_code", "VARCHAR(100) NOT NULL DEFAULT ''"),
    ]

    with eng.connect() as conn:
        # 检查已有列
        inspector = __import__("sqlalchemy", fromlist=["inspect"]).inspect(eng)
        existing = {c["name"] for c in inspector.get_columns("drawings")}

        for col_name, col_type in new_columns:
            if col_name not in existing:
                try:
                    conn.exec_driver_sql(
                        f"ALTER TABLE drawings ADD COLUMN {col_name} {col_type}"
                    )
                    import logging
                    logging.getLogger(__name__).info("Added column drawings.%s", col_name)
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).warning(
                        "Failed to add column drawings.%s: %s", col_name, exc
                    )
        conn.commit()
