
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ProcessedEvent
from app.schemas import EventListResponse


router = APIRouter(prefix="/v1/events", tags=["Events"])


@router.get("", response_model=EventListResponse)
def list_events(
    machine_id: str | None = None,
    event_code: str | None = None,
    severity: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):

    if start_time and (
        start_time.tzinfo is None or start_time.utcoffset() is None
    ):
        raise HTTPException(422, "start_time requires timezone")

    if end_time and (
        end_time.tzinfo is None or end_time.utcoffset() is None
    ):
        raise HTTPException(422, "end_time requires timezone")

    if start_time and end_time and start_time > end_time:
        raise HTTPException(
            422,
            "start_time cannot be later than end_time",
        )

    query = select(ProcessedEvent)

    if machine_id:
        query = query.where(
            ProcessedEvent.machine_id == machine_id
        )

    if event_code:
        query = query.where(
            ProcessedEvent.event_code == event_code.strip().upper()
        )

    if severity:
        query = query.where(
            ProcessedEvent.severity == severity.upper()
        )

    if start_time:
        query = query.where(
            ProcessedEvent.timestamp >= start_time
        )

    if end_time:
        query = query.where(
            ProcessedEvent.timestamp <= end_time
        )

    total_count = db.scalar(
        select(func.count()).select_from(
            query.subquery()
        )
    )

    items = db.scalars(
        query.order_by(
            desc(ProcessedEvent.timestamp),
            desc(ProcessedEvent.event_id),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "items": items,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
    }
