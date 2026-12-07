
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ScheduledTask
from app.schemas import (
    TaskCreate,
    TaskResponse,
    ExecutionResponse,
)
from app.services.task_service import (
    create_task,
    get_task,
    pause_task,
    resume_task,
    delete_task,
    get_executions,
)


router = APIRouter(prefix="/v1/tasks", tags=["Tasks"])


@router.post("", response_model=TaskResponse, status_code=201)
def create(payload: TaskCreate, db: Session = Depends(get_db)):

    if payload.machine_id not in ["ETCH-001", "ETCH-002"]:
        raise HTTPException(404, "Machine not found")

    return create_task(db, payload)


@router.get("", response_model=list[TaskResponse])
def list_all(db: Session = Depends(get_db)):

    return db.scalars(
        select(ScheduledTask).where(
            ScheduledTask.status != "DELETED"
        )
    ).all()


@router.get("/{task_id}", response_model=TaskResponse)
def retrieve(task_id: int, db: Session = Depends(get_db)):
    return get_task(db, task_id)


@router.patch("/{task_id}/pause", response_model=TaskResponse)
def pause(task_id: int, db: Session = Depends(get_db)):
    return pause_task(db, task_id)


@router.patch("/{task_id}/resume", response_model=TaskResponse)
def resume(task_id: int, db: Session = Depends(get_db)):
    return resume_task(db, task_id)


@router.delete("/{task_id}", status_code=204)
def delete(task_id: int, db: Session = Depends(get_db)):
    delete_task(db, task_id)


@router.get(
    "/{task_id}/executions",
    response_model=list[ExecutionResponse]
)
def executions(task_id: int, db: Session = Depends(get_db)):
    return get_executions(db, task_id)
