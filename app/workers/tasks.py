
import csv
from datetime import datetime, timezone

import httpx

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.workers.celery_app import celery_app
from app.database import SessionLocal
from app.models import (
    ScheduledTask,
    EventCodeRule,
    ProcessedEvent,
    ExecutionHistory,
)
from app.utils.csv_processor import parse_csv


SIMULATOR_URL = "http://api:8000"


@celery_app.task(
    bind=True,
    name="app.workers.tasks.process_equipment_task",
    max_retries=2,
    default_retry_delay=5,
)
def process_equipment_task(self, task_id: int):

    with SessionLocal() as db:

        execution = ExecutionHistory(
            task_id=task_id,
            status="RUNNING",
            started_at=datetime.now(timezone.utc),
        )

        db.add(execution)
        db.commit()
        db.refresh(execution)

        try:

            task = db.scalar(
                select(ScheduledTask)
                .where(ScheduledTask.task_id == task_id)
            )

            if not task:
                execution.status = "SKIPPED"
                execution.finished_at = datetime.now(timezone.utc)
                db.commit()
                return

            if task.status in ["PAUSED", "DELETED", "COMPLETED"]:
                execution.status = "SKIPPED"
                execution.finished_at = datetime.now(timezone.utc)
                db.commit()
                return

            # Request simulator metadata.
            response = httpx.post(
                f"{SIMULATOR_URL}/v1/simulator/download",
                json={
                    "machine_id": task.machine_id,
                    "last_processed_cursor": task.last_processed_cursor,
                },
                timeout=15,
            )

            if response.status_code == 204:

                execution.status = "SKIPPED"
                execution.finished_at = datetime.now(timezone.utc)
                db.commit()
                return

            response.raise_for_status()

            metadata = response.json()

            execution.file_name = metadata["file_name"]
            execution.start_cursor = metadata["start_cursor"]
            execution.end_cursor = metadata["end_cursor"]

            # Persist file info now so a later failure still records it
            # (the except block rolls back anything uncommitted).
            db.commit()

            # Download CSV.
            csv_response = httpx.get(
                f"{SIMULATOR_URL}{metadata['download_url']}",
                timeout=15,
            )

            csv_response.raise_for_status()

            # Validate the complete file before writing events.
            events = parse_csv(csv_response.text)

            if not events:
                raise ValueError("Snapshot contains no records")

            if (
                events[0]["cursor"] != metadata["start_cursor"]
                or events[-1]["cursor"] != metadata["end_cursor"]
            ):
                raise ValueError("CSV and metadata cursor ranges differ")

            if any(
                event["cursor"] <= task.last_processed_cursor
                for event in events
            ):
                raise ValueError("CSV contains already processed cursors")

            if len(events) > 500:
                raise ValueError("Snapshot exceeds 500 rows")

            execution.records_downloaded = len(events)

            # Retrieve currently active event codes.
            rules = db.scalars(
                select(EventCodeRule).where(
                    EventCodeRule.is_active.is_(True)
                )
            ).all()

            active_rules = {
                rule.event_code: rule.severity
                for rule in rules
            }

            matching_events = []

            for event in events:

                severity = active_rules.get(
                    event["event_code"]
                )

                if severity is None:
                    continue

                matching_events.append({
                    "machine_id": task.machine_id,
                    "cursor": event["cursor"],
                    "timestamp": event["timestamp"],
                    "event_code": event["event_code"],
                    "severity": severity,
                })

            # Atomic persistence of events, cursor and success history.
            with db.begin_nested():

                if matching_events:

                    statement = (
                        insert(ProcessedEvent)
                        .values(matching_events)
                        .on_conflict_do_nothing(
                            index_elements=["machine_id", "cursor"]
                        )
                    )

                    result = db.execute(statement)

                    execution.matching_events_stored = (
                        result.rowcount or 0
                    )

                # Unregistered events also advance the cursor.
                task.last_processed_cursor = metadata["end_cursor"]

                execution.status = "SUCCESS"
                execution.finished_at = datetime.now(timezone.utc)

            db.commit()

        except Exception as exc:

            db.rollback()

            # Record failure in a separate transaction.
            execution = db.get(
                ExecutionHistory,
                execution.execution_id,
            )

            if execution:
                execution.status = "FAILED"
                execution.finished_at = datetime.now(timezone.utc)
                execution.error_message = str(exc)[:1000]
                db.commit()

            # Bounded retry for transient failures.
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc)

            raise
