
from datetime import datetime, timezone, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ScheduledTask, ExecutionHistory


def get_task(db: Session, task_id: int):
    task = db.get(ScheduledTask, task_id)

    if not task:
        raise HTTPException(404, "Task not found")

    return task


def create_task(db: Session, payload):

    task = ScheduledTask(
        machine_id=payload.machine_id,
        start_at=payload.start_at,
        stop_at=payload.stop_at,
        interval_minutes=payload.interval_minutes,
        status="ACTIVE",
        last_processed_cursor=0,
    )

    db.add(task)
    db.commit()
    db.refresh(task)

    return task


def pause_task(db: Session, task_id: int):
    task = get_task(db, task_id)

    if task.status == "ACTIVE":
        task.status = "PAUSED"
        db.commit()

    return task


def resume_task(db: Session, task_id: int):
    task = get_task(db, task_id)

    if task.status == "PAUSED":

        if datetime.now(timezone.utc) >= task.stop_at:
            task.status = "COMPLETED"
        else:
            task.status = "ACTIVE"

        db.commit()

    return task


def delete_task(db: Session, task_id: int):
    task = get_task(db, task_id)

    task.status = "DELETED"
    task.deleted_at = datetime.now(timezone.utc)

    db.commit()


def list_tasks(db: Session):
    return db.scalars(
        select(ScheduledTask)
    ).all()


def get_executions(db: Session, task_id: int):

    get_task(db, task_id)

    return db.scalars(
        select(ExecutionHistory)
        .where(ExecutionHistory.task_id == task_id)
        .order_by(ExecutionHistory.started_at.desc())
    ).all()




def get_due_time(task, now=None):

    now = now or datetime.now(timezone.utc)

    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    if now < task.start_at:
        return None

    elapsed = now - task.start_at

    occurrence = int(
        elapsed.total_seconds()
        // (task.interval_minutes * 60)
    )

    return task.start_at + timedelta(
        minutes=occurrence * task.interval_minutes
    )



