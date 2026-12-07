
from datetime import datetime, timedelta, timezone


def test_create_task(client):

    now = datetime.now(timezone.utc)

    payload = {
        "machine_id": "ETCH-001",
        "start_at": now.isoformat(),
        "stop_at": (now + timedelta(hours=1)).isoformat(),
        "interval_minutes": 5,
    }

    response = client.post("/v1/tasks", json=payload)

    assert response.status_code == 201

    assert response.json()["status"] == "ACTIVE"


def test_invalid_interval(client):

    now = datetime.now(timezone.utc)

    payload = {
        "machine_id": "ETCH-001",
        "start_at": now.isoformat(),
        "stop_at": (now + timedelta(hours=1)).isoformat(),
        "interval_minutes": 0,
    }

    response = client.post("/v1/tasks", json=payload)

    assert response.status_code == 422


def test_pause_and_resume(client):

    now = datetime.now(timezone.utc)

    payload = {
        "machine_id": "ETCH-001",
        "start_at": now.isoformat(),
        "stop_at": (now + timedelta(hours=1)).isoformat(),
        "interval_minutes": 5,
    }

    created = client.post("/v1/tasks", json=payload)
    task_id = created.json()["task_id"]

    paused = client.patch(
        f"/v1/tasks/{task_id}/pause"
    )

    assert paused.json()["status"] == "PAUSED"

    resumed = client.patch(
        f"/v1/tasks/{task_id}/resume"
    )

    assert resumed.json()["status"] == "ACTIVE"


def test_delete_task_is_soft_delete(client, db_session):
    from app.models import ScheduledTask

    now = datetime.now(timezone.utc)

    created = client.post(
        "/v1/tasks",
        json={
            "machine_id": "ETCH-001",
            "start_at": now.isoformat(),
            "stop_at": (now + timedelta(hours=1)).isoformat(),
            "interval_minutes": 5,
        },
    )
    task_id = created.json()["task_id"]

    response = client.delete(f"/v1/tasks/{task_id}")

    assert response.status_code == 204
    assert response.content == b""

    # Row is preserved, only its status changes.
    db_session.expire_all()
    task = db_session.get(ScheduledTask, task_id)

    assert task is not None
    assert task.status == "DELETED"
    assert task.deleted_at is not None

    # Deleted tasks no longer appear in the list...
    listed = client.get("/v1/tasks").json()
    assert task_id not in [t["task_id"] for t in listed]

    # ...but their execution history is still reachable.
    assert client.get(f"/v1/tasks/{task_id}/executions").status_code == 200


def test_delete_missing_task_returns_404(client):

    assert client.delete("/v1/tasks/9999").status_code == 404
