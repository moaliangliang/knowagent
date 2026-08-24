"""HITL 审计日志辅助。

记录审批请求的完整生命周期：
  - 创建（pending）
  - 批准（approved）
  - 拒绝（rejected）
  - 超时（expired）
  - 执行结果
"""

from __future__ import annotations

import json
import logging
import time

from app.harness.events import AuditLogger, AuditEntry

logger = logging.getLogger("knowagent.hitl.audit")


def log_approval_created(
    request_id: str,
    user_id: str,
    tool_name: str,
    params: dict,
):
    """记录审批请求创建。"""
    AuditLogger(verbose=False).log(AuditEntry(
        timestamp=time.time(),
        user_id=user_id,
        user_role="user",
        tool_name=f"hitl:request:{tool_name}",
        params={"request_id": request_id, **params},
        success=True,
        request_id=request_id,
    ))


def log_approval_resolved(
    request_id: str,
    tool_name: str,
    status: str,  # approved | rejected | expired
    resolved_by: str,
    execution_result: str | None = None,
    success: bool | None = None,
):
    """记录审批请求完成。"""
    AuditLogger(verbose=False).log(AuditEntry(
        timestamp=time.time(),
        user_id=resolved_by,
        user_role="user" if resolved_by != "system" else "system",
        tool_name=f"hitl:{status}:{tool_name}",
        params={
            "request_id": request_id,
            "status": status,
            "execution_success": success,
        },
        success=success if success is not None else True,
        result=execution_result or "",
        request_id=request_id,
    ))


def query_approval_audit(
    db_session,
    user_id: str | None = None,
    tool_name: str | None = None,
    limit: int = 50,
    days: int | None = None,
) -> list[dict]:
    """查询审批审计日志。"""
    audit = AuditLogger(db_session=db_session)
    return audit.query(
        limit=limit,
        user_id=user_id,
        tool_name=tool_name,
        days=days,
    )
