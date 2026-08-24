"""审批请求数据库模型。

记录 Agent 发起的需要人工确认的操作。
支持同步（对话内确认）和异步（WeCom 审批卡片）两种模式。
"""

import uuid
from datetime import datetime, timezone, timedelta

from sqlalchemy import Column, String, Text, DateTime, Boolean, JSON, Float, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.db.models import Base


class ApprovalRequest(Base):
    """审批请求——一次需要人工确认的 Agent 操作。"""
    __tablename__ = "approval_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(String(20), unique=True, nullable=False, index=True)

    # ── 操作信息 ──
    tool_name = Column(String(100), nullable=False, index=True)
    params = Column(JSON, nullable=False)
    preview = Column(Text, nullable=False)
    mutation_type = Column(String(20), default="update")  # create / update / delete / approve / system

    # ── 请求来源 ──
    user_id = Column(String(100), nullable=False, index=True)
    user_name = Column(String(100), default="")
    conversation_id = Column(String(100), nullable=True)

    # ── 审批状态 ──
    status = Column(String(20), default="pending", index=True)  # pending | approved | rejected | expired | cancelled
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(100), nullable=True)
    resolve_comment = Column(Text, nullable=True)

    # ── 超时 ──
    expires_at = Column(DateTime, nullable=False)

    # ── WeCom ──
    wecom_msg_id = Column(String(100), nullable=True)

    # ── 执行结果 ──
    executed_at = Column(DateTime, nullable=True)
    execution_success = Column(Boolean, nullable=True)
    execution_result = Column(Text, nullable=True)

    def is_expired(self) -> bool:
        """是否已超时。"""
        return datetime.now(timezone.utc) > self.expires_at

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "tool_name": self.tool_name,
            "params": self.params,
            "preview": self.preview,
            "mutation_type": self.mutation_type,
            "user_id": self.user_id,
            "user_name": self.user_name,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolved_by": self.resolved_by,
            "resolve_comment": self.resolve_comment,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }


def init_approval_db():
    """创建审批相关表（需在应用启动时调用）。"""
    from app.db.models import engine
    ApprovalRequest.__table__.create(engine, checkfirst=True)
