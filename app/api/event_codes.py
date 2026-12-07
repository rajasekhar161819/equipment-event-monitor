
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import EventCodeRule
from app.schemas import EventCodeCreate, EventCodeResponse


router = APIRouter(prefix="/v1/event-codes", tags=["Event Codes"])


@router.post("", response_model=EventCodeResponse, status_code=201)
def create_event_code(
    payload: EventCodeCreate,
    db: Session = Depends(get_db),
):

    existing = db.scalar(
        select(EventCodeRule).where(
            EventCodeRule.event_code == payload.event_code,
            EventCodeRule.is_active.is_(True),
        )
    )

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Event code already exists",
        )

    # Reuse an inactive rule if one exists.
    rule = db.scalar(
        select(EventCodeRule).where(
            EventCodeRule.event_code == payload.event_code,
            EventCodeRule.is_active.is_(False),
        )
    )

    if rule:
        rule.event_description = payload.event_description
        rule.severity = payload.severity.value
        rule.is_active = True
    else:
        rule = EventCodeRule(
            event_code=payload.event_code,
            event_description=payload.event_description,
            severity=payload.severity.value,
            is_active=True,
        )
        db.add(rule)

    db.commit()
    db.refresh(rule)

    return rule


@router.get("", response_model=list[EventCodeResponse])
def list_event_codes(db: Session = Depends(get_db)):

    return db.scalars(
        select(EventCodeRule).where(
            EventCodeRule.is_active.is_(True)
        )
    ).all()


@router.delete("/{event_code}", status_code=204)
def delete_event_code(
    event_code: str,
    db: Session = Depends(get_db),
):

    code = event_code.strip().upper()

    rule = db.scalar(
        select(EventCodeRule).where(
            EventCodeRule.event_code == code,
            EventCodeRule.is_active.is_(True),
        )
    )

    if not rule:
        raise HTTPException(404, "Event code not found")

    rule.is_active = False

    db.commit()
