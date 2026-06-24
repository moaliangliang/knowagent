import json
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.deps import require_admin
from app.db.models import Conversation, Message, MessageFeedback
from app.db.session import get_db

logger = logging.getLogger("knowagent.analytics")
router = APIRouter()


@router.get("/analytics/summary")
def get_summary(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    """获取分析概览数据"""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # ── 会话数 ──
    total_conversations = db.query(func.count(Conversation.id)).scalar() or 0
    recent_conversations = db.query(func.count(Conversation.id)).filter(
        Conversation.created_at >= since
    ).scalar() or 0

    # ── 消息数 ──
    total_messages = db.query(func.count(Message.id)).scalar() or 0
    recent_messages = db.query(func.count(Message.id)).filter(
        Message.created_at >= since
    ).scalar() or 0

    # ── 反馈统计 ──
    total_feedback = db.query(func.count(MessageFeedback.id)).scalar() or 0
    helpful = db.query(func.count(MessageFeedback.id)).filter(
        MessageFeedback.feedback == "helpful"
    ).scalar() or 0
    not_helpful = db.query(func.count(MessageFeedback.id)).filter(
        MessageFeedback.feedback == "not_helpful"
    ).scalar() or 0
    recent_helpful = db.query(func.count(MessageFeedback.id)).filter(
        MessageFeedback.feedback == "helpful",
        MessageFeedback.created_at >= since,
    ).scalar() or 0
    recent_not_helpful = db.query(func.count(MessageFeedback.id)).filter(
        MessageFeedback.feedback == "not_helpful",
        MessageFeedback.created_at >= since,
    ).scalar() or 0

    # ── 热门搜索词（从最近消息中提取用户 query）──
    recent_user_msgs = (
        db.query(Message.content)
        .filter(
            Message.role == "user",
            Message.created_at >= since,
        )
        .all()
    )
    top_queries_raw = Counter()
    for (content,) in recent_user_msgs:
        # 取前 50 字符作为关键词
        short = content.strip()[:80]
        if short:
            top_queries_raw[short] += 1
    top_queries = [
        {"query": q, "count": c}
        for q, c in top_queries_raw.most_common(20)
    ]

    # ── 活跃用户（按 conversation 去重估算）──
    unique_convs = db.query(func.count(func.distinct(Message.conversation_id))).filter(
        Message.created_at >= since,
        Message.role == "user",
    ).scalar() or 0

    return {
        "period_days": days,
        "total_conversations": total_conversations,
        "recent_conversations": recent_conversations,
        "total_messages": total_messages,
        "recent_messages": recent_messages,
        "total_feedback": total_feedback,
        "helpful": helpful,
        "not_helpful": not_helpful,
        "helpful_rate": round(helpful / (helpful + not_helpful) * 100, 1) if (helpful + not_helpful) > 0 else 0,
        "recent_helpful": recent_helpful,
        "recent_not_helpful": recent_not_helpful,
        "recent_helpful_rate": round(recent_helpful / (recent_helpful + recent_not_helpful) * 100, 1) if (recent_helpful + recent_not_helpful) > 0 else 0,
        "top_queries": top_queries,
        "daily_active_conversations": unique_convs,
    }


@router.get("/analytics/feedback-trend")
def get_feedback_trend(
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    """按天统计反馈趋势"""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    trend = {}

    # 初始化每天的数据
    for i in range(days):
        day = (datetime.now(timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%d")
        trend[day] = {"helpful": 0, "not_helpful": 0, "total": 0}

    rows = (
        db.query(
            func.date(MessageFeedback.created_at).label("day"),
            MessageFeedback.feedback,
            func.count(MessageFeedback.id).label("cnt"),
        )
        .filter(MessageFeedback.created_at >= since)
        .group_by(func.date(MessageFeedback.created_at), MessageFeedback.feedback)
        .all()
    )

    for day_str, fb, cnt in rows:
        if day_str in trend:
            trend[day_str][fb] = cnt
            trend[day_str]["total"] += cnt

    result = [{"date": d, **trend[d]} for d in sorted(trend.keys())]
    return result
