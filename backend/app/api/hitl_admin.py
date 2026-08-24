"""HITL 管理后台 API。

提供审批队列查看、强制操作、审计查询等管理功能。
"""

from __future__ import annotations

import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_admin
from app.db.session import get_db
from app.hitl.store import get_store
from app.hitl.cleanup import cleanup_and_notify, get_stats
from app.hitl.audit import query_approval_audit
from app.hitl.preview import get_display_name

logger = logging.getLogger("knowagent.hitl.admin")

router = APIRouter(prefix="/api/hitl/admin", tags=["hitl-admin"])


@router.get("/pending")
async def list_pending(
    user_id: str | None = Query(None),
    _admin: dict = Depends(require_admin),
):
    """查看待审批请求列表。"""
    store = get_store()
    pending = store.list_pending(user_id=user_id)

    return {
        "total": len(pending),
        "items": [
            {
                "request_id": p["request_id"],
                "tool_name": p["tool_name"],
                "display_name": get_display_name(p["tool_name"]),
                "preview": p.get("preview", ""),
                "user_id": p.get("user_id", ""),
                "user_name": p.get("user_name", ""),
                "created_at": p.get("created_at", ""),
                "mutation_type": p.get("mutation_type", ""),
            }
            for p in pending
        ],
    }


class ForceActionRequest(BaseModel):
    request_id: str
    action: str  # "approve" | "reject" | "cancel"
    reason: str = ""


@router.post("/force-action")
async def force_action(
    req: ForceActionRequest,
    _admin: dict = Depends(require_admin),
):
    """管理员强制操作（绕过审批或取消待审批）。"""
    store = get_store()
    pending = store.get(req.request_id)

    if not pending:
        raise HTTPException(status_code=404, detail="审批请求不存在")

    if pending["status"] != "pending":
        raise HTTPException(status_code=400, detail=f"请求状态不是 pending: {pending['status']}")

    if req.action == "approve":
        # 管理员强制批准
        from app.agent.nodes import execute_approved_mutation
        result = execute_approved_mutation(pending["tool_name"], pending["params"])
        success = not result.startswith("Error")

        store.update(req.request_id, {
            "status": "approved",
            "resolved_at": time.time(),
            "resolved_by": f"admin:{_admin.get('sub', 'unknown')}",
            "resolve_comment": req.reason or "管理员强制批准",
            "execution_success": success,
            "execution_result": result[:1000],
        })

        return {
            "status": "approved",
            "tool_name": get_display_name(pending["tool_name"]),
            "result": result[:500],
            "success": success,
        }

    elif req.action == "reject":
        store.update(req.request_id, {
            "status": "rejected",
            "resolved_at": time.time(),
            "resolved_by": f"admin:{_admin.get('sub', 'unknown')}",
            "resolve_comment": req.reason or "管理员强制驳回",
        })

        return {"status": "rejected", "tool_name": get_display_name(pending["tool_name"])}

    elif req.action == "cancel":
        store.update(req.request_id, {
            "status": "cancelled",
            "resolved_at": time.time(),
            "resolved_by": f"admin:{_admin.get('sub', 'unknown')}",
            "resolve_comment": req.reason or "管理员取消",
        })

        return {"status": "cancelled", "tool_name": get_display_name(pending["tool_name"])}

    raise HTTPException(status_code=400, detail=f"未知操作: {req.action}")


@router.post("/cleanup")
async def run_cleanup(
    _admin: dict = Depends(require_admin),
):
    """手动触发超时清理。"""
    count = cleanup_and_notify()
    return {"expired_count": count}


@router.get("/stats")
async def get_hitl_stats(
    _admin: dict = Depends(require_admin),
):
    """获取 HITL 状态统计。"""
    return get_stats()


@router.get("/analytics")
async def get_analytics(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    """获取审批统计面板数据。"""
    from sqlalchemy import text

    try:
        # 1. 总览
        overview = db.execute(text("""
            SELECT
                COALESCE(SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END), 0) AS pending,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
                COALESCE(SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END), 0) AS expired,
                COUNT(*) AS total
            FROM approval_requests
            WHERE created_at >= NOW() - INTERVAL '1 day' * :days
        """), {"days": days}).fetchone()

        # 2. 按操作类型
        by_tool = db.execute(text("""
            SELECT
                tool_name,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
                COALESCE(SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END), 0) AS expired,
                ROUND(
                    AVG(CASE
                        WHEN resolved_at IS NOT NULL AND created_at IS NOT NULL
                        THEN EXTRACT(EPOCH FROM (resolved_at - created_at))
                        ELSE NULL
                    END)
                )::integer AS avg_response_seconds
            FROM approval_requests
            WHERE created_at >= NOW() - INTERVAL '1 day' * :days
            GROUP BY tool_name
            ORDER BY total DESC
            LIMIT 15
        """), {"days": days}).fetchall()

        # 3. 按用户
        by_user = db.execute(text("""
            SELECT
                user_id,
                user_name,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
                ROUND(
                    AVG(CASE
                        WHEN resolved_at IS NOT NULL AND created_at IS NOT NULL
                        THEN EXTRACT(EPOCH FROM (resolved_at - created_at))
                        ELSE NULL
                    END)
                )::integer AS avg_response_seconds
            FROM approval_requests
            WHERE created_at >= NOW() - INTERVAL '1 day' * :days
            GROUP BY user_id, user_name
            ORDER BY total DESC
            LIMIT 10
        """), {"days": days}).fetchall()

        # 4. 近 7 天趋势
        trend = db.execute(text("""
            SELECT
                DATE(created_at) AS day,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
                COALESCE(SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END), 0) AS expired
            FROM approval_requests
            WHERE created_at >= NOW() - INTERVAL '7 days'
            GROUP BY DATE(created_at)
            ORDER BY day
        """)).fetchall()

        # 5. 小时热度
        hourly = db.execute(text("""
            SELECT
                EXTRACT(HOUR FROM created_at)::integer AS hour,
                COUNT(*) AS total
            FROM approval_requests
            WHERE created_at >= NOW() - INTERVAL '7 days'
            GROUP BY hour
            ORDER BY hour
        """)).fetchall()

        # 6. 响应时间分布
        response_dist = db.execute(text("""
            SELECT
                CASE
                    WHEN diff_seconds < 60 THEN '<1分钟'
                    WHEN diff_seconds < 300 THEN '1-5分钟'
                    WHEN diff_seconds < 600 THEN '5-10分钟'
                    WHEN diff_seconds < 900 THEN '10-15分钟'
                    ELSE '>15分钟'
                END AS bucket,
                COUNT(*) AS count
            FROM (
                SELECT
                    EXTRACT(EPOCH FROM (resolved_at - created_at)) AS diff_seconds
                FROM approval_requests
                WHERE resolved_at IS NOT NULL
                  AND created_at >= NOW() - INTERVAL '1 day' * :days
            ) t
            GROUP BY bucket
            ORDER BY MIN(diff_seconds)
        """), {"days": days}).fetchall()

        # 7. 执行成功率
        exec_success = db.execute(text("""
            SELECT
                COALESCE(SUM(CASE WHEN execution_success = true THEN 1 ELSE 0 END), 0) AS succeeded,
                COALESCE(SUM(CASE WHEN execution_success = false THEN 1 ELSE 0 END), 0) AS failed
            FROM approval_requests
            WHERE status = 'approved'
              AND created_at >= NOW() - INTERVAL '1 day' * :days
        """), {"days": days}).fetchone()

        # 转换结果
        def row_to_dict(row, keys):
            return {k: v for k, v in zip(keys, row)}

        overview_keys = ["pending", "approved", "rejected", "expired", "total"]
        by_tool_keys = ["tool_name", "total", "approved", "rejected", "expired", "avg_response_seconds"]
        by_user_keys = ["user_id", "user_name", "total", "approved", "rejected", "avg_response_seconds"]
        trend_keys = ["day", "total", "approved", "rejected", "expired"]
        hourly_keys = ["hour", "total"]
        dist_keys = ["bucket", "count"]
        exec_keys = ["succeeded", "failed"]

        pending_count = int(overview[0]) if overview else 0
        approved_count = int(overview[1]) if overview else 0
        rejected_count = int(overview[2]) if overview else 0
        expired_count = int(overview[3]) if overview else 0
        total_count = int(overview[4]) if overview else 0

        return {
            "overview": {
                "pending": pending_count,
                "approved": approved_count,
                "rejected": rejected_count,
                "expired": expired_count,
                "total": total_count,
                "approval_rate": round(approved_count / (approved_count + rejected_count) * 100, 1)
                    if (approved_count + rejected_count) > 0 else 0,
                "avg_response_seconds": round(
                    sum(
                        r[5] if r[5] else 0
                        for r in (by_tool or [])
                    ) / max(len([r for r in (by_tool or []) if r[5]]), 1)
                ) if by_tool else 0,
            },
            "by_tool": [
                {
                    "tool_name": r[0],
                    "display_name": get_display_name(r[0]),
                    "total": int(r[1]),
                    "approved": int(r[2]),
                    "rejected": int(r[3]),
                    "expired": int(r[4]),
                    "avg_response_seconds": int(r[5]) if r[5] else None,
                    "approval_rate": round(int(r[2]) / (int(r[2]) + int(r[3])) * 100, 1)
                        if (int(r[2]) + int(r[3])) > 0 else 0,
                }
                for r in (by_tool or [])
            ],
            "by_user": [
                {
                    "user_id": r[0],
                    "user_name": r[1] or r[0],
                    "total": int(r[2]),
                    "approved": int(r[3]),
                    "rejected": int(r[4]),
                    "avg_response_seconds": int(r[5]) if r[5] else None,
                    "approval_rate": round(int(r[3]) / (int(r[3]) + int(r[4])) * 100, 1)
                        if (int(r[3]) + int(r[4])) > 0 else 0,
                }
                for r in (by_user or [])
            ],
            "trend": [
                {
                    "day": str(r[0]),
                    "total": int(r[1]),
                    "approved": int(r[2]),
                    "rejected": int(r[3]),
                    "expired": int(r[4]),
                }
                for r in (trend or [])
            ],
            "hourly": [
                {"hour": int(r[0]), "total": int(r[1])}
                for r in (hourly or [])
            ],
            "response_distribution": [
                {"bucket": r[0], "count": int(r[1])}
                for r in (response_dist or [])
            ],
            "execution_success_rate": round(
                int(exec_success[0]) / (int(exec_success[0]) + int(exec_success[1])) * 100, 1
            ) if exec_success and (int(exec_success[0]) + int(exec_success[1])) > 0 else 0,
        }

    except Exception as e:
        logger.error(f"Analytics query failed: {e}")
        return {"error": str(e)}


@router.get("/audit")
async def get_audit_log(
    user_id: str | None = Query(None),
    tool_name: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    days: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    """查询审批审计日志。"""
    logs = query_approval_audit(
        db_session=db,
        user_id=user_id,
        tool_name=tool_name,
        limit=limit,
        days=days,
    )
    return {"total": len(logs), "items": logs}
