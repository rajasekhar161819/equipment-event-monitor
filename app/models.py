
from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class EventCodeRule(Base):
    __tablename__ = "event_code_rules"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )

    event_code: Mapped[str] = mapped_column(
        String(100), index=True
    )

    event_description: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    severity: Mapped[str] = mapped_column(
        String(20), default="INFO"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, index=True
    )


class ScheduledTask(Base):
    __tablename__ = "scheduled_tasks"

    task_id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )

    machine_id: Mapped[str] = mapped_column(
        String(50), index=True
    )

    status: Mapped[str] = mapped_column(
        String(20), default="ACTIVE", index=True
    )

    start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    stop_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    interval_minutes: Mapped[int] = mapped_column(
        Integer
    )

    last_processed_cursor: Mapped[int] = mapped_column(
        Integer, default=0
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ExecutionHistory(Base):
    __tablename__ = "execution_history"

    execution_id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )

    task_id: Mapped[int] = mapped_column(
        ForeignKey("scheduled_tasks.task_id"),
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(20), default="RUNNING"
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    file_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    start_cursor: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    end_cursor: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    records_downloaded: Mapped[int] = mapped_column(
        Integer, default=0
    )

    matching_events_stored: Mapped[int] = mapped_column(
        Integer, default=0
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    __table_args__ = (
        UniqueConstraint(
            "machine_id",
            "cursor",
            name="uq_machine_cursor"
        ),
        Index(
            "ix_event_machine_timestamp",
            "machine_id",
            "timestamp"
        ),
        Index(
            "ix_event_code_timestamp",
            "event_code",
            "timestamp"
        ),
        Index(
            "ix_event_severity_timestamp",
            "severity",
            "timestamp"
        ),
    )

    event_id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )

    machine_id: Mapped[str] = mapped_column(
        String(50)
    )

    cursor: Mapped[int] = mapped_column(Integer)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )

    event_code: Mapped[str] = mapped_column(
        String(100), index=True
    )

    severity: Mapped[str] = mapped_column(
        String(20)
    )
