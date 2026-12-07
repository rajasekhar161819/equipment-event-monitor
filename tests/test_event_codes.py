
def test_event_code_normalization(client):

    response = client.post(
        "/v1/event-codes",
        json={
            "event_code": " temp_high ",
            "event_description": "High temperature",
            "severity": "WARNING",
        },
    )

    assert response.status_code == 201

    assert response.json()["event_code"] == "TEMP_HIGH"


def test_duplicate_event_code(client):

    payload = {
        "event_code": "TEMP_HIGH",
        "severity": "WARNING",
    }

    client.post("/v1/event-codes", json=payload)

    response = client.post(
        "/v1/event-codes",
        json=payload,
    )

    assert response.status_code == 409


def test_invalid_severity(client):

    response = client.post(
        "/v1/event-codes",
        json={
            "event_code": "TEMP_HIGH",
            "severity": "URGENT",
        },
    )

    assert response.status_code == 422
