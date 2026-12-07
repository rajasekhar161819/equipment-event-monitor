
from celery import Celery

from app.config import settings


celery_app = Celery(
    "equipment_monitor",
    broker=settings.redis_url,
    include=[
        "app.workers.tasks",
        "app.workers.scheduler",
    ],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,

    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",

    beat_schedule={
        "check-due-equipment-tasks": {
            "task": "app.workers.scheduler.dispatch_due_tasks",
            "schedule": settings.scheduler_poll_seconds,
        }
    },

    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
