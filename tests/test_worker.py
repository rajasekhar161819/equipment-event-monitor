"""Worker pipeline tests.

The simulator HTTP calls are mocked and the database is the isolated SQLite
test DB, so neither Redis nor the real simulator is needed. The Celery task is
called directly (synchronously).
"""

import httpx
import pytest
from sqlalchemy import func, select

from app.models import ExecutionHistory, ProcessedEvent, ScheduledTask
from app.workers import tasks as worker
from app.workers.tasks import process_equipment_task


CSV_HEADER = "cursor,timestamp,event_code\n"

DEFAULT_ROWS = [
    (1, "2026-11-19T10:00:00Z", "TEMP_HIGH"),
    (2, "2026-11-19T10:00:03Z", "MOTOR_FAILURE"),
    (3, "2026-11-19T10:00:06Z", "UNKNOWN_NOISE"),
    (4, "2026-11-19T10:00:09Z", "TEMP_HIGH"),
]


def make_csv(rows):
    return CSV_HEADER + "".join(f"{c},{t},{e}\n" for c, t, e in rows)


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=httpx.Request("GET", "http://test"),
                response=httpx.Response(self.status_code),
            )


@pytest.fixture
def simulator(monkeypatch, session_factory):
    """Patch DB sessions + httpx. Returns a configurator for the fake simulator."""

    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    state = {"post": None, "get": None, "post_calls": []}

    def fake_post(url, json=None, timeout=None):
        state["post_calls"].append(json)
        result = state["post"]
        if isinstance(result, Exception):
            raise result
        return result

    def fake_get(url, timeout=None):
        result = state["get"]
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(worker.httpx, "post", fake_post)
    monkeypatch.setattr(worker.httpx, "get", fake_get)

    def serve(rows=DEFAULT_ROWS, csv_text=None, start=None, end=None):
        start = start if start is not None else rows[0][0]
        end = end if end is not None else rows[-1][0]
        name = f"ETCH-001_{start}_{end}.csv"
        state["post"] = FakeResponse(
            200,
            {
                "machine_id": "ETCH-001",
                "file_name": name,
                "start_cursor": start,
                "end_cursor": end,
                "download_url": f"/v1/simulator/files/{name}",
            },
        )
        state["get"] = FakeResponse(
            200, text=csv_text if csv_text is not None else make_csv(rows)
        )

    serve.state = state
    return serve


def reload_task(db_session, task_id):
    db_session.expire_all()
    return db_session.get(ScheduledTask, task_id)


def all_events(db_session):
    db_session.expire_all()
    return db_session.scalars(
        select(ProcessedEvent).order_by(ProcessedEvent.cursor)
    ).all()


def executions(db_session, task_id):
    db_session.expire_all()
    return db_session.scalars(
        select(ExecutionHistory)
        .where(ExecutionHistory.task_id == task_id)
        .order_by(ExecutionHistory.execution_id)
    ).all()


# ---------------------------------------------------------------- success --

def test_worker_success_saves_matching_events(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    make_rule("MOTOR_FAILURE", "CRITICAL")
    task = make_task()

    simulator()
    process_equipment_task(task.task_id)

    events = all_events(db_session)

    # 4 rows downloaded, UNKNOWN_NOISE (cursor 3) is not registered.
    assert [e.cursor for e in events] == [1, 2, 4]
    assert all(e.machine_id == "ETCH-001" for e in events)
    assert "UNKNOWN_NOISE" not in [e.event_code for e in events]

    # Cursor advances to end_cursor, including the unmatched row.
    assert reload_task(db_session, task.task_id).last_processed_cursor == 4

    # Simulator was asked from the task's cursor.
    assert simulator.state["post_calls"][0] == {
        "machine_id": "ETCH-001",
        "last_processed_cursor": 0,
    }

    # Execution history.
    [run] = executions(db_session, task.task_id)
    assert run.status == "SUCCESS"
    assert run.file_name == "ETCH-001_1_4.csv"
    assert (run.start_cursor, run.end_cursor) == (1, 4)
    assert run.records_downloaded == 4
    assert run.matching_events_stored == 3
    assert run.finished_at is not None
    assert run.error_message is None


def test_worker_with_no_matching_rules_still_advances_cursor(
    simulator, make_task, db_session
):
    task = make_task()

    simulator()
    process_equipment_task(task.task_id)

    assert all_events(db_session) == []
    assert reload_task(db_session, task.task_id).last_processed_cursor == 4

    [run] = executions(db_session, task.task_id)
    assert run.status == "SUCCESS"
    assert run.records_downloaded == 4
    assert run.matching_events_stored == 0


def test_worker_no_new_events_is_skipped(simulator, make_task, db_session):
    task = make_task(last_processed_cursor=10)

    simulator.state["post"] = FakeResponse(204)
    process_equipment_task(task.task_id)

    [run] = executions(db_session, task.task_id)
    assert run.status == "SKIPPED"
    assert run.records_downloaded == 0
    assert run.matching_events_stored == 0
    assert run.file_name is None
    assert reload_task(db_session, task.task_id).last_processed_cursor == 10


@pytest.mark.parametrize("status", ["PAUSED", "DELETED", "COMPLETED"])
def test_worker_skips_inactive_task(simulator, make_task, db_session, status):
    task = make_task(status=status)

    simulator()
    process_equipment_task(task.task_id)

    [run] = executions(db_session, task.task_id)
    assert run.status == "SKIPPED"
    assert simulator.state["post_calls"] == []  # never called the simulator
    assert reload_task(db_session, task.task_id).last_processed_cursor == 0


# --------------------------------------------------------------- severity --

def test_severity_is_copied_from_active_rule(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    make_rule("MOTOR_FAILURE", "CRITICAL")
    task = make_task()

    simulator()
    process_equipment_task(task.task_id)

    by_cursor = {e.cursor: e.severity for e in all_events(db_session)}

    assert by_cursor == {1: "WARNING", 2: "CRITICAL", 4: "WARNING"}


def test_changing_rule_later_does_not_change_stored_severity(
    simulator, make_rule, make_task, db_session
):
    rule = make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    simulator(rows=[(1, "2026-11-19T10:00:00Z", "TEMP_HIGH")])
    process_equipment_task(task.task_id)

    rule.severity = "CRITICAL"
    db_session.commit()

    simulator(rows=[(2, "2026-11-19T10:00:03Z", "TEMP_HIGH")])
    process_equipment_task(task.task_id)

    by_cursor = {e.cursor: e.severity for e in all_events(db_session)}

    assert by_cursor == {1: "WARNING", 2: "CRITICAL"}


def test_inactive_rule_is_not_matched(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING", active=False)
    task = make_task()

    simulator()
    process_equipment_task(task.task_id)

    assert all_events(db_session) == []


# ------------------------------------------------------------ idempotency --

def test_processing_same_file_twice_does_not_duplicate(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    make_rule("MOTOR_FAILURE", "CRITICAL")
    task = make_task()

    simulator()
    process_equipment_task(task.task_id)
    assert len(all_events(db_session)) == 3

    # Simulate a duplicate delivery / crash-before-ack: cursor is back at 0
    # so the very same file is downloaded and processed again.
    task = reload_task(db_session, task.task_id)
    task.last_processed_cursor = 0
    db_session.commit()

    process_equipment_task(task.task_id)

    assert len(all_events(db_session)) == 3  # still 3, enforced by DB

    first, second = executions(db_session, task.task_id)
    assert first.matching_events_stored == 3
    assert second.status == "SUCCESS"
    assert second.matching_events_stored == 0  # conflicts ignored


def test_same_cursor_on_different_machines_is_allowed(
    simulator, make_rule, make_task, make_event, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task(machine_id="ETCH-001")

    # Event identity is (machine_id, cursor): ETCH-002/cursor 1 must not block.
    from datetime import datetime, timezone

    make_event(
        1,
        datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc),
        machine_id="ETCH-002",
    )

    simulator(rows=[(1, "2026-11-19T10:00:00Z", "TEMP_HIGH")])
    process_equipment_task(task.task_id)

    assert len(all_events(db_session)) == 2


def test_unique_constraint_enforced_by_database(make_event, db_session):
    from datetime import datetime, timezone
    from sqlalchemy.exc import IntegrityError

    ts = datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc)

    make_event(1, ts)

    with pytest.raises(IntegrityError):
        make_event(1, ts)

    db_session.rollback()


# ---------------------------------------------------------------- failure --

def assert_failed_and_unchanged(db_session, task_id, cursor_before=0):
    assert reload_task(db_session, task_id).last_processed_cursor == cursor_before
    assert all_events(db_session) == []

    runs = executions(db_session, task_id)
    assert runs, "a failed attempt must still be recorded"
    assert all(r.status == "FAILED" for r in runs)
    assert all(r.error_message for r in runs)
    assert all(r.finished_at is not None for r in runs)


def test_failed_download_request_leaves_cursor_unchanged(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task(last_processed_cursor=0)

    simulator.state["post"] = httpx.ConnectError("simulator unreachable")

    with pytest.raises(httpx.ConnectError):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)


def test_simulator_http_500_is_a_failed_attempt(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    simulator.state["post"] = FakeResponse(500)

    with pytest.raises(httpx.HTTPStatusError):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)


def test_failed_file_fetch_leaves_cursor_unchanged(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    simulator()
    simulator.state["get"] = FakeResponse(404)

    with pytest.raises(httpx.HTTPStatusError):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)

    # File name / range were learned before the failure and are kept.
    [run] = executions(db_session, task.task_id)[:1]
    assert run.file_name == "ETCH-001_1_4.csv"


@pytest.mark.parametrize(
    "bad_csv",
    [
        # wrong header
        "cursor,time,code\n1,2026-11-19T10:00:00Z,TEMP_HIGH\n",
        # non-numeric cursor
        CSV_HEADER + "abc,2026-11-19T10:00:00Z,TEMP_HIGH\n",
        # bad timestamp
        CSV_HEADER + "1,not-a-time,TEMP_HIGH\n",
        # timestamp without timezone
        CSV_HEADER + "1,2026-11-19T10:00:00,TEMP_HIGH\n",
        # empty event code
        CSV_HEADER + "1,2026-11-19T10:00:00Z,\n",
        # cursors not increasing
        CSV_HEADER
        + "2,2026-11-19T10:00:00Z,TEMP_HIGH\n"
        + "1,2026-11-19T10:00:03Z,TEMP_HIGH\n",
        # header only / no rows
        CSV_HEADER,
        # empty body
        "",
    ],
)
def test_malformed_csv_leaves_cursor_unchanged(
    simulator, make_rule, make_task, db_session, bad_csv
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    simulator(rows=[(1, "x", "x"), (2, "x", "x")], csv_text=bad_csv, start=1, end=2)

    with pytest.raises(Exception):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)


def test_good_rows_before_a_bad_row_are_not_persisted(
    simulator, make_rule, make_task, db_session
):
    """Validation happens on the whole file before anything is written."""
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    csv_text = (
        CSV_HEADER
        + "1,2026-11-19T10:00:00Z,TEMP_HIGH\n"
        + "2,2026-11-19T10:00:03Z,TEMP_HIGH\n"
        + "3,broken-timestamp,TEMP_HIGH\n"
    )
    simulator(rows=[(1, "x", "x"), (3, "x", "x")], csv_text=csv_text)

    with pytest.raises(ValueError):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)


def test_csv_metadata_mismatch_is_a_failed_attempt(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    # Metadata claims 1..10 but the CSV only holds 1..4.
    simulator(start=1, end=10)

    with pytest.raises(ValueError, match="cursor ranges differ"):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id)


def test_csv_with_already_processed_cursors_is_rejected(
    simulator, make_rule, make_task, db_session
):
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task(last_processed_cursor=2)

    simulator()  # rows 1..4 overlap cursor 2

    with pytest.raises(ValueError, match="already processed"):
        process_equipment_task(task.task_id)

    assert_failed_and_unchanged(db_session, task.task_id, cursor_before=2)


def test_recovery_after_failure_processes_the_same_range(
    simulator, make_rule, make_task, db_session
):
    """A failed attempt must not skip data: the next attempt gets it."""
    make_rule("TEMP_HIGH", "WARNING")
    task = make_task()

    simulator.state["post"] = httpx.ConnectError("down")
    with pytest.raises(httpx.ConnectError):
        process_equipment_task(task.task_id)

    simulator()  # simulator is back
    process_equipment_task(task.task_id)

    assert [e.cursor for e in all_events(db_session)] == [1, 4]
    assert reload_task(db_session, task.task_id).last_processed_cursor == 4

    statuses = [r.status for r in executions(db_session, task.task_id)]
    assert statuses == ["FAILED", "SUCCESS"]
