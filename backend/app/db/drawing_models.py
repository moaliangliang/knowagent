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
    status = Column(String(20), default="parsing")  # parsing, parsed, no_file, failed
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
    Base.metadata.create_all(bind=engine or default_engine)
