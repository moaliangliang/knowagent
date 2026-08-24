"""HITL 定时清理与维护。

负责:
  - 定时清理超时审批请求
  - 通知请求人审批已超时
  - 恢复因审批挂起的 Agent 会话
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from app.hitl.store import get_store
from app.hitl.wecom_approval import send_execution_notification
from app.hitl.preview import get_display_name

logger = logging.getLogger("knowagent.hitl.cleanup")


def cleanup_and_notify() -> int:
    """清理超时审批，并发送通知。

    Returns:
        过期数量
    """
    store = get_store()
    pending_list = store.list_pending()

    expired_count = 0
    now = time.time()
    # 15 分钟超时
    timeout_seconds = 15 * 60

    for req in pending_list:
        created_at = req.get("created_at", 0)
        if isinstance(created_at, str):
            try:
                created_at = datetime.fromisoformat(created_at).timestamp()
            except (ValueError, TypeError):
                created_at = 0

        if now - created_at > timeout_seconds:
            # 标记为超时
            store.update(req["request_id"], {
                "status": "expired",
                "resolved_at": now,
                "resolve_comment": "审批超时，自动驳回",
            })
            expired_count += 1

            # 通知请求人（可选，仅在 WeCom 配置时有效）
            try:
                send_execution_notification(
                    req["request_id"],
                    req["tool_name"],
                    "⏰ 审批超时，操作已自动驳回",
                    success=False,
                    resolved_by="system",
                )
            except Exception:
                pass

            logger.info(f"Approval expired: {req['request_id']} ({req['tool_name']})")

    if expired_count:
        logger.info(f"HITL cleanup: {expired_count} requests expired")

    return expired_count


def get_stats() -> dict:
    """获取 HITL 状态统计。"""
    store = get_store()
    pending = store.list_pending()

    pending_count = len(pending)
    # 按工具名统计
    by_tool: dict[str, int] = {}
    for req in pending:
        tool = req.get("tool_name", "unknown")
        by_tool[tool] = by_tool.get(tool, 0) + 1

    return {
        "pending_count": pending_count,
        "by_tool": by_tool,
        "oldest_pending": _get_oldest_time(pending),
    }


def _get_oldest_time(pending_list: list[dict]) -> float | None:
    """获取最早的待审批时间。"""
    oldest = None
    for req in pending_list:
        t = req.get("created_at", 0)
        if isinstance(t, str):
            try:
                t = datetime.fromisoformat(t).timestamp()
            except (ValueError, TypeError):
                continue
        if oldest is None or t < oldest:
            oldest = t
    return oldest
