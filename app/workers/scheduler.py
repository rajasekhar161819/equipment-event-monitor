
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, func

from app.database import SessionLocal
from app.models import ScheduledTask, ExecutionHistory
from app.services.task_service import get_due_time
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.scheduler.dispatch_due_tasks")
def dispatch_due_tasks():

    now = datetime.now(timezone.utc)

    with SessionLocal() as db:

        tasks = db.scalars(
            select(ScheduledTask).where(
                ScheduledTask.status == "ACTIVE"
            )
        ).all()

        for task in tasks:

            if now >= task.stop_at:
                task.status = "COMPLETED"
                continue

            due_time = get_due_time(task, now)

            if due_time is None:
                continue

            already_executed = db.scalar(
                select(func.count())
                .select_from(ExecutionHistory)
                .where(
                    ExecutionHistory.task_id == task.task_id,
                    ExecutionHistory.started_at >= due_time,
                    ExecutionHistory.started_at < due_time +  timedelta(minutes=task.interval_minutes),
                )
            )

            if already_executed:
                continue

            from app.workers.tasks import process_equipment_task

            process_equipment_task.delay(task.task_id)

        db.commit()
