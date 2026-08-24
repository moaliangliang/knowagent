from celery import Celery

from app.config import settings

celery_app = Celery(
    "knowledge_agent",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]

# ── 定时任务 ──
# 运行 beat: celery -A app.celery_app beat --loglevel=info
celery_app.conf.beat_schedule = {
    "hitl-cleanup-expired-every-5min": {
        "task": "app.tasks.hitl_cleanup_expired",
        "schedule": 300.0,  # 每 5 分钟清理超时审批
    },
}

# Ensure tasks are registered with the worker
import app.tasks  # noqa: F401
