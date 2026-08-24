"""审批请求存储层。

管理 Agent 发出的待审批操作请求。
支持 Redis（快速读写 + 自动过期）和 SQLAlchemy（持久化）双写。

分层：
  - MemoryStore: 内存队列（开发/测试用）
  - RedisStore: Redis 队列（生产用，作为前置缓存）
  - DbStore: 数据库持久化（最终的权威存储）
  - PendingApprovalStore: 统一入口，自动选择存储后端
"""

from __future__ import annotations

import json
import logging
import uuid
import time
from datetime import datetime, timezone, timedelta
from typing import Any
from contextvars import ContextVar

logger = logging.getLogger("knowagent.hitl")


# ── 常量 ──

REQUEST_ID_PREFIX = "req_"
APPROVAL_TTL_MINUTES = 15  # 审批超时时间
MAX_PENDING_PER_USER = 3   # 同一用户最多待审批数


# ── 工具函数 ──

def generate_request_id() -> str:
    """生成唯一审批请求ID。"""
    return f"{REQUEST_ID_PREFIX}{uuid.uuid4().hex[:12]}"


# ── 内存存储（开发/测试用）──

class MemoryStore:
    """内存审批队列。"""

    def __init__(self):
        self._store: dict[str, dict] = {}

    def save(self, request: dict) -> None:
        self._store[request["request_id"]] = request

    def get(self, request_id: str) -> dict | None:
        return self._store.get(request_id)

    def update(self, request_id: str, updates: dict) -> None:
        if request_id in self._store:
            self._store[request_id].update(updates)

    def list_pending(self, user_id: str | None = None) -> list[dict]:
        results = []
        for req in self._store.values():
            if req.get("status") == "pending":
                if not user_id or req.get("user_id") == user_id:
                    results.append(req)
        return results

    def count_pending(self, user_id: str) -> int:
        return len(self.list_pending(user_id))

    def delete(self, request_id: str) -> None:
        self._store.pop(request_id, None)


# ── 数据库存储（持久化） ──

class DbStore:
    """SQLAlchemy 审批队列存储。"""

    def __init__(self, db_session=None):
        self._db = db_session

    def _get_db(self):
        if self._db:
            return self._db
        from app.db.models import SessionLocal
        return SessionLocal()

    def save(self, request: dict) -> None:
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            expires_at = datetime.fromtimestamp(
                request.get("created_at", time.time()), tz=timezone.utc
            ) + timedelta(minutes=APPROVAL_TTL_MINUTES)

            record = ApprovalRequest(
                request_id=request["request_id"],
                tool_name=request["tool_name"],
                params=request["params"],
                preview=request["preview"],
                mutation_type=request.get("mutation_type", "update"),
                user_id=request["user_id"],
                user_name=request.get("user_name", ""),
                conversation_id=request.get("conversation_id"),
                status="pending",
                expires_at=expires_at,
            )
            db.add(record)
            db.commit()
        except Exception as e:
            logger.error(f"DbStore.save failed: {e}")
            db.rollback()
        finally:
            if not self._db:
                db.close()

    def get(self, request_id: str) -> dict | None:
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            record = db.query(ApprovalRequest).filter(
                ApprovalRequest.request_id == request_id
            ).first()
            return record.to_dict() if record else None
        except Exception as e:
            logger.error(f"DbStore.get failed: {e}")
            return None
        finally:
            if not self._db:
                db.close()

    def update(self, request_id: str, updates: dict) -> None:
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            db.query(ApprovalRequest).filter(
                ApprovalRequest.request_id == request_id
            ).update(updates)
            db.commit()
        except Exception as e:
            logger.error(f"DbStore.update failed: {e}")
            db.rollback()
        finally:
            if not self._db:
                db.close()

    def list_pending(self, user_id: str | None = None) -> list[dict]:
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            query = db.query(ApprovalRequest).filter(
                ApprovalRequest.status == "pending"
            )
            if user_id:
                query = query.filter(ApprovalRequest.user_id == user_id)
            records = query.order_by(ApprovalRequest.created_at.desc()).limit(50).all()
            return [r.to_dict() for r in records]
        except Exception as e:
            logger.error(f"DbStore.list_pending failed: {e}")
            return []
        finally:
            if not self._db:
                db.close()

    def count_pending(self, user_id: str) -> int:
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            return db.query(ApprovalRequest).filter(
                ApprovalRequest.status == "pending",
                ApprovalRequest.user_id == user_id,
            ).count()
        except Exception as e:
            logger.error(f"DbStore.count_pending failed: {e}")
            return 0
        finally:
            if not self._db:
                db.close()

    def expire_old(self) -> int:
        """将超时的待审批请求标记为 expired。返回过期数量。"""
        db = self._get_db()
        try:
            from app.db.approval_models import ApprovalRequest
            now = datetime.now(timezone.utc)
            expired = db.query(ApprovalRequest).filter(
                ApprovalRequest.status == "pending",
                ApprovalRequest.expires_at <= now,
            ).update(
                {"status": "expired", "updated_at": now},
                synchronize_session=False,
            )
            db.commit()
            return expired
        except Exception as e:
            logger.error(f"DbStore.expire_old failed: {e}")
            db.rollback()
            return 0
        finally:
            if not self._db:
                db.close()


# ── 统一入口 ──

class PendingApprovalStore:
    """审批请求存储统一入口。

    使用方式:
        store = PendingApprovalStore()
        store.save(request)
        request = store.get(request_id)
        store.update(request_id, {"status": "approved"})
    """

    def __init__(self, db_session=None, use_redis: bool = False):
        self._memory = MemoryStore()
        self._db = DbStore(db_session)
        self._redis = None
        if use_redis:
            try:
                import redis as redis_mod
                from app.config import settings
                self._redis = redis_mod.from_url(
                    getattr(settings, "redis_url", "redis://localhost:6379/0")
                )
            except Exception:
                logger.warning("Redis not available, falling back to memory+db")

    def save(self, request: dict) -> None:
        """保存审批请求。"""
        self._memory.save(request)
        self._db.save(request)
        if self._redis:
            try:
                key = f"hitl:approval:{request['request_id']}"
                self._redis.setex(key, APPROVAL_TTL_MINUTES * 60, json.dumps(request))
            except Exception:
                pass

    def get(self, request_id: str) -> dict | None:
        """获取审批请求（优先 Redis → 内存 → 数据库）。"""
        if self._redis:
            try:
                data = self._redis.get(f"hitl:approval:{request_id}")
                if data:
                    return json.loads(data)
            except Exception:
                pass
        req = self._memory.get(request_id)
        if req:
            return req
        return self._db.get(request_id)

    def update(self, request_id: str, updates: dict) -> None:
        """更新审批请求状态。"""
        self._memory.update(request_id, updates)
        self._db.update(request_id, updates)
        if self._redis:
            try:
                req = self._memory.get(request_id) or self._db.get(request_id)
                if req:
                    req.update(updates)
                    self._redis.setex(
                        f"hitl:approval:{request_id}",
                        APPROVAL_TTL_MINUTES * 60,
                        json.dumps(req),
                    )
            except Exception:
                pass

    def list_pending(self, user_id: str | None = None) -> list[dict]:
        """列出待审批请求。"""
        return self._db.list_pending(user_id)

    def count_pending(self, user_id: str) -> int:
        """统计用户的待审批请求数。"""
        return self._db.count_pending(user_id)

    def can_submit(self, user_id: str) -> tuple[bool, str]:
        """检查用户是否还可以提交审批请求。"""
        count = self.count_pending(user_id)
        if count >= MAX_PENDING_PER_USER:
            return False, f"当前有 {count} 个待审批请求（上限 {MAX_PENDING_PER_USER}），请等待处理后再提交"
        return True, ""


# ── 全局单例 ──

_store: ContextVar[PendingApprovalStore | None] = ContextVar("_pending_approval_store", default=None)


def get_store(db_session=None) -> PendingApprovalStore:
    """获取全局审批队列存储实例。"""
    store = _store.get()
    if store is None:
        store = PendingApprovalStore(db_session)
        _store.set(store)
    return store


def cleanup_expired() -> int:
    """清理超时审批。"""
    store = get_store()
    return store._db.expire_old()
