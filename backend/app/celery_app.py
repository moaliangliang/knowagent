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

# Ensure tasks are registered with the worker
import app.tasks  # noqa: F401
