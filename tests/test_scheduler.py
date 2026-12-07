"""Due-task dispatch and start/stop boundary behaviour.

Redis is never touched: process_equipment_task.delay is replaced by a mock
and "now" is frozen so the tests are deterministic.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.models import ExecutionHistory, ScheduledTask
from app.workers import scheduler
from app.workers.tasks import process_equipment_task


T0 = datetime(2026, 11, 19, 8, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def dispatch(monkeypatch, session_factory):
    """Returns (run_dispatch(now), delay_mock)."""

    delay = MagicMock()
    monkeypatch.setattr(process_equipment_task, "delay", delay)
    monkeypatch.setattr(scheduler, "SessionLocal", session_factory)

    def run(now):
        class FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return now

        monkeypatch.setattr(scheduler, "datetime", FrozenDatetime)
        scheduler.dispatch_due_tasks()

    return run, delay


def test_due_task_is_enqueued_once(dispatch, make_task, db_session):
    run, delay = dispatch

    task = make_task(
        start_at=T0,
        stop_at=T0 + timedelta(hours=1),
        interval_minutes=5,
    )

    # 08:02 -> slot 08:00 is due.
    run(T0 + timedelta(minutes=2))
    delay.assert_called_once_with(task.task_id)

    # The worker starts and records its attempt for that slot.
    db_session.add(
        ExecutionHistory(
            task_id=task.task_id,
            status="RUNNING",
            started_at=T0 + timedelta(minutes=2, seconds=1),
        )
    )
    db_session.commit()

    # Beat ticks again later in the same 5-minute slot: no second dispatch.
    run(T0 + timedelta(minutes=4))
    assert delay.call_count == 1


def test_next_slot_is_dispatched_again(dispatch, make_task, db_session):
    run, delay = dispatch

    task = make_task(start_at=T0, stop_at=T0 + timedelta(hours=1))

    db_session.add(
        ExecutionHistory(
            task_id=task.task_id,
            status="SUCCESS",
            started_at=T0 + timedelta(seconds=3),
        )
    )
    db_session.commit()

    # Interval is anchored to start_at: 08:05 is a new slot.
    run(T0 + timedelta(minutes=5, seconds=1))

    delay.assert_called_once_with(task.task_id)


def test_task_not_dispatched_before_start(dispatch, make_task):
    run, delay = dispatch

    make_task(start_at=T0, stop_at=T0 + timedelta(hours=1))

    run(T0 - timedelta(seconds=1))

    delay.assert_not_called()


def test_task_dispatched_exactly_at_start(dispatch, make_task):
    run, delay = dispatch

    task = make_task(start_at=T0, stop_at=T0 + timedelta(hours=1))

    run(T0)

    delay.assert_called_once_with(task.task_id)


def test_no_new_run_at_stop_time(dispatch, make_task, db_session):
    run, delay = dispatch

    stop = T0 + timedelta(hours=1)
    task = make_task(start_at=T0, stop_at=stop, interval_minutes=5)

    # Exactly at stop_at -> must NOT start a run, task completes.
    run(stop)

    delay.assert_not_called()

    db_session.expire_all()
    assert db_session.get(ScheduledTask, task.task_id).status == "COMPLETED"


def test_no_new_run_after_stop_time(dispatch, make_task, db_session):
    run, delay = dispatch

    stop = T0 + timedelta(hours=1)
    task = make_task(start_at=T0, stop_at=stop)

    run(stop + timedelta(minutes=30))

    delay.assert_not_called()

    db_session.expire_all()
    assert db_session.get(ScheduledTask, task.task_id).status == "COMPLETED"


def test_run_allowed_just_before_stop(dispatch, make_task):
    run, delay = dispatch

    stop = T0 + timedelta(hours=1)
    task = make_task(start_at=T0, stop_at=stop)

    run(stop - timedelta(seconds=1))

    delay.assert_called_once_with(task.task_id)


@pytest.mark.parametrize("status", ["PAUSED", "DELETED", "COMPLETED"])
def test_inactive_tasks_are_not_dispatched(dispatch, make_task, status):
    run, delay = dispatch

    make_task(start_at=T0, stop_at=T0 + timedelta(hours=1), status=status)

    run(T0 + timedelta(minutes=1))

    delay.assert_not_called()


@pytest.mark.xfail(
    reason=(
        "Known gap: de-duplication relies on ExecutionHistory, which is only "
        "written once a worker starts. Two Beat ticks before the worker picks "
        "the job up enqueue the same slot twice."
    ),
    strict=True,
)
def test_double_tick_before_worker_starts_enqueues_once(dispatch, make_task):
    run, delay = dispatch

    make_task(start_at=T0, stop_at=T0 + timedelta(hours=1))

    run(T0 + timedelta(seconds=1))
    run(T0 + timedelta(seconds=11))

    assert delay.call_count == 1
