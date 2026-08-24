"""EventBus — 审计日志 + 生命周期事件。

适配后端:
- 审计日志写入数据库（PostgreSQL audit_logs 表）
- 同时支持文件 JSONL 回退
- 每次工具执行都有完整记录（谁、什么、何时、结果）
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

logger = logging.getLogger("knowagent.harness")


# ── 审计日志条目 ─────────────────────────────────────────


@dataclass
class AuditEntry:
    """一条审计日志。"""
    timestamp: float
    user_id: str
    user_role: str
    tool_name: str
    params: dict = field(default_factory=dict)
    result: str = ""
    success: bool = True
    duration: float = 0.0
    error: str = ""
    request_id: str = ""

    def to_dict(self) -> dict:
        return {
            "time": datetime.fromtimestamp(self.timestamp).isoformat(),
            "user_id": self.user_id,
            "user_role": self.user_role,
            "tool": self.tool_name,
            "params": _truncate_params(self.params),
            "success": self.success,
            "duration": round(self.duration, 3),
            "error": self.error[:500] if self.error else "",
            "request_id": self.request_id,
        }


# ── 事件总线 ─────────────────────────────────────────────


class EventBus:
    """轻量事件总线。"""

    def __init__(self):
        self._listeners: dict[str, list[Callable]] = defaultdict(list)

    def on(self, event: str):
        def decorator(fn: Callable) -> Callable:
            self._listeners[event].append(fn)
            return fn
        return decorator

    def emit(self, event: str, **data) -> list[Any]:
        results = []
        for listener in self._listeners.get(event, []):
            try:
                results.append(listener(**data))
            except Exception as e:
                logger.warning(f"Event handler error [{event}]: {e}")
        return results


_bus = EventBus()


def get_bus() -> EventBus:
    return _bus


# ── 审计日志器 ───────────────────────────────────────────


def init_audit_db() -> None:
    """创建 audit_logs 表（需在应用启动时调用）。"""
    from sqlalchemy import text

    from app.db.models import engine

    ddl = """
        CREATE TABLE IF NOT EXISTS audit_logs (
            id SERIAL PRIMARY KEY,
            user_id VARCHAR(100),
            user_role VARCHAR(50),
            tool_name VARCHAR(200),
            params JSONB,
            success BOOLEAN,
            duration FLOAT,
            error TEXT,
            request_id VARCHAR(50),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """
    with engine.connect() as conn:
        conn.execute(text(ddl))
        conn.commit()


def _get_session():
    """懒加载 DB session（未显式传入时使用默认 SessionLocal）。"""
    from app.db.models import SessionLocal

    return SessionLocal()


class AuditLogger:
    """审计日志记录器。

    同时写入:
    1. PostgreSQL（优先，需 audit_logs 表，未传 db_session 时自动懒加载）
    2. JSONL 文件（回退）
    3. logging 模块（配置 verbose=True 时）
    """

    def __init__(self, db_session=None, log_dir: str | None = None, verbose: bool = False):
        self.db = db_session
        self.log_dir = log_dir or os.path.expanduser("~/.knowagent/logs")
        self.verbose = verbose
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    def log(self, entry: AuditEntry) -> None:
        """记录一条审计日志。"""
        # 1. 写入 JSONL 文件
        self._write_jsonl(entry)

        # 2. 写入数据库（db_session 为 None 时自动创建并关闭）
        self._write_db(entry)

        # 3. 控制台输出（verbose 模式）
        if self.verbose:
            status = "✅" if entry.success else "❌"
            print(f"  {status} [{entry.user_id}] {entry.tool_name} ({entry.duration:.1f}s)")

    def _write_jsonl(self, entry: AuditEntry) -> None:
        try:
            log_file = os.path.join(self.log_dir,
                                    f"audit_{datetime.now().strftime('%Y%m')}.jsonl")
            data = entry.to_dict()
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(data, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.warning(f"Failed to write audit JSONL: {e}")

    def _write_db(self, entry: AuditEntry) -> None:
        own_session = False
        db = self.db
        if db is None:
            try:
                db = _get_session()
                own_session = True
            except Exception as e:
                logger.warning(f"Failed to open audit DB session: {e}")
                return
        try:
            db.execute(
                """INSERT INTO audit_logs
                   (user_id, user_role, tool_name, params, success, duration, error, request_id)
                   VALUES (:user_id, :user_role, :tool_name, :params, :success, :duration, :error, :request_id)""",
                {
                    "user_id": entry.user_id,
                    "user_role": entry.user_role,
                    "tool_name": entry.tool_name,
                    "params": json.dumps(_truncate_params(entry.params), ensure_ascii=False),
                    "success": entry.success,
                    "duration": entry.duration,
                    "error": entry.error[:500],
                    "request_id": entry.request_id,
                },
            )
            db.commit()
        except Exception as e:
            logger.warning(f"Failed to write audit DB: {e}")
        finally:
            if own_session:
                db.close()

    def query(self, limit: int = 50, user_id: str | None = None,
              tool_name: str | None = None, days: int | None = None) -> list[dict]:
        """查询审计日志。"""
        own_session = False
        db = self.db
        if db is None:
            try:
                db = _get_session()
                own_session = True
            except Exception:
                return self._query_jsonl(limit)
        try:
            sql = "SELECT * FROM audit_logs WHERE 1=1"
            params = {}
            if user_id:
                sql += " AND user_id = :user_id"
                params["user_id"] = user_id
            if tool_name:
                sql += " AND tool_name = :tool_name"
                params["tool_name"] = tool_name
            if days:
                sql += " AND created_at >= NOW() - INTERVAL '1 day' * :days"
                params["days"] = days
            sql += " ORDER BY created_at DESC LIMIT :limit"
            params["limit"] = limit
            rows = db.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        except Exception:
            return self._query_jsonl(limit)
        finally:
            if own_session:
                db.close()

    def _query_jsonl(self, limit: int = 50) -> list[dict]:
        files = sorted(
            f for f in os.listdir(self.log_dir)
            if f.startswith("audit_") and f.endswith(".jsonl")
        ) if os.path.isdir(self.log_dir) else []
        if not files:
            return []
        entries = []
        try:
            with open(os.path.join(self.log_dir, files[-1]), encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            entries.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
        except Exception:
            pass
        return entries[-limit:]


def _truncate_params(params: dict, max_len: int = 200) -> dict:
    """截断参数值，避免审计日志过大。"""
    result = {}
    for k, v in params.items():
        if isinstance(v, str) and len(v) > max_len:
            result[k] = v[:max_len] + "..."
        else:
            result[k] = v
    return result
