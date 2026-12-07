
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def db_session():

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


# --------------------------------------------------------------------------
# Shared helpers for worker / scheduler / events tests
# --------------------------------------------------------------------------

from datetime import datetime, timedelta, timezone

from app.models import (
    EventCodeRule,
    ExecutionHistory,
    ProcessedEvent,
    ScheduledTask,
)


@pytest.fixture
def session_factory(db_session):
    """New sessions bound to the SAME in-memory database as db_session.

    Worker and scheduler code open their own sessions (SessionLocal), so tests
    patch SessionLocal with this factory instead of touching PostgreSQL.
    """
    return sessionmaker(
        bind=db_session.get_bind(),
        autoflush=False,
        expire_on_commit=False,
    )


@pytest.fixture
def make_rule(db_session):
    def _make(code="TEMP_HIGH", severity="WARNING", active=True):
        rule = EventCodeRule(
            event_code=code,
            event_description=None,
            severity=severity,
            is_active=active,
        )
        db_session.add(rule)
        db_session.commit()
        return rule

    return _make


@pytest.fixture
def make_task(db_session):
    def _make(
        machine_id="ETCH-001",
        start_at=None,
        stop_at=None,
        interval_minutes=5,
        status="ACTIVE",
        last_processed_cursor=0,
    ):
        now = datetime.now(timezone.utc)
        task = ScheduledTask(
            machine_id=machine_id,
            start_at=start_at or now - timedelta(hours=1),
            stop_at=stop_at or now + timedelta(hours=1),
            interval_minutes=interval_minutes,
            status=status,
            last_processed_cursor=last_processed_cursor,
        )
        db_session.add(task)
        db_session.commit()
        return task

    return _make


@pytest.fixture
def make_event(db_session):
    def _make(
        cursor,
        timestamp,
        machine_id="ETCH-001",
        event_code="TEMP_HIGH",
        severity="WARNING",
    ):
        event = ProcessedEvent(
            machine_id=machine_id,
            cursor=cursor,
            timestamp=timestamp,
            event_code=event_code,
            severity=severity,
        )
        db_session.add(event)
        db_session.commit()
        return event

    return _make
