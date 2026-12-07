from datetime import datetime, timedelta, timezone

import pytest


BASE = datetime(2026, 11, 19, 10, 0, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.isoformat()


@pytest.fixture
def seeded(make_event):
    """25 events, one every 10s, cursors 1..25, mixed codes/machines."""
    events = []
    for i in range(1, 26):
        events.append(
            make_event(
                cursor=i,
                timestamp=BASE + timedelta(seconds=10 * i),
                machine_id="ETCH-001" if i <= 20 else "ETCH-002",
                event_code="TEMP_HIGH" if i % 2 else "MOTOR_FAILURE",
                severity="WARNING" if i % 2 else "CRITICAL",
            )
        )
    return events


def get(client, **params):
    return client.get("/v1/events", params=params)


# ------------------------------------------------------------------ shape --

def test_response_shape(client, seeded):
    body = get(client, page_size=1).json()

    assert set(body) == {"items", "total_count", "page", "page_size"}
    assert set(body["items"][0]) == {
        "event_id",
        "machine_id",
        "cursor",
        "timestamp",
        "event_code",
        "severity",
    }
    assert body["page"] == 1
    assert body["page_size"] == 1


def test_timestamps_are_timezone_aware(client, seeded):
    ts = get(client, page_size=1).json()["items"][0]["timestamp"]

    parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    assert parsed.utcoffset() == timedelta(0)


def test_empty_result(client):
    body = get(client).json()

    assert body == {"items": [], "total_count": 0, "page": 1, "page_size": 20}


# ------------------------------------------------------------- pagination --

def test_default_pagination(client, seeded):
    body = get(client).json()

    assert body["page"] == 1
    assert body["page_size"] == 20
    assert len(body["items"]) == 20
    assert body["total_count"] == 25


def test_second_page_and_total_count(client, seeded):
    body = get(client, page=2, page_size=10).json()

    assert len(body["items"]) == 10
    assert body["total_count"] == 25
    assert body["page"] == 2


def test_last_partial_page(client, seeded):
    body = get(client, page=3, page_size=10).json()

    assert len(body["items"]) == 5
    assert body["total_count"] == 25


def test_page_beyond_end_is_empty_but_keeps_total(client, seeded):
    body = get(client, page=99, page_size=10).json()

    assert body["items"] == []
    assert body["total_count"] == 25


def test_pages_do_not_overlap_and_cover_everything(client, seeded):
    ids = []
    for page in (1, 2, 3):
        ids += [i["event_id"] for i in get(client, page=page, page_size=10).json()["items"]]

    assert len(ids) == 25
    assert len(set(ids)) == 25


def test_total_count_is_before_pagination_with_filters(client, seeded):
    body = get(client, machine_id="ETCH-001", page_size=5).json()

    assert len(body["items"]) == 5
    assert body["total_count"] == 20


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": -1},
        {"page_size": 0},
        {"page_size": 101},
    ],
)
def test_invalid_pagination_is_422(client, params):
    assert get(client, **params).status_code == 422


def test_page_size_100_is_allowed(client):
    assert get(client, page_size=100).status_code == 200


# --------------------------------------------------------------- ordering --

def test_sorted_by_timestamp_descending(client, seeded):
    items = get(client, page_size=100).json()["items"]
    stamps = [i["timestamp"] for i in items]

    assert stamps == sorted(stamps, reverse=True)
    assert items[0]["cursor"] == 25
    assert items[-1]["cursor"] == 1


def test_ties_are_broken_by_event_id_descending(client, make_event):
    same = BASE

    a = make_event(1, same)
    b = make_event(2, same)
    c = make_event(3, same)
    newer = make_event(4, same + timedelta(seconds=1))

    ids = [i["event_id"] for i in get(client).json()["items"]]

    assert ids == [newer.event_id, c.event_id, b.event_id, a.event_id]


def test_ordering_is_stable_across_pages_with_ties(client, make_event):
    for cursor in range(1, 8):
        make_event(cursor, BASE)  # all identical timestamps

    page1 = get(client, page=1, page_size=4).json()["items"]
    page2 = get(client, page=2, page_size=4).json()["items"]

    ids = [i["event_id"] for i in page1 + page2]

    assert ids == sorted(ids, reverse=True)
    assert len(set(ids)) == 7


# ----------------------------------------------------------- time filters --

def test_start_and_end_bounds_are_inclusive(client, seeded):
    start = BASE + timedelta(seconds=100)  # cursor 10
    end = BASE + timedelta(seconds=150)    # cursor 15

    body = get(client, start_time=iso(start), end_time=iso(end), page_size=100).json()

    cursors = sorted(i["cursor"] for i in body["items"])

    assert cursors == [10, 11, 12, 13, 14, 15]  # both edges included
    assert body["total_count"] == 6


def test_start_time_only(client, seeded):
    body = get(client, start_time=iso(BASE + timedelta(seconds=240)), page_size=100).json()

    assert sorted(i["cursor"] for i in body["items"]) == [24, 25]


def test_end_time_only(client, seeded):
    body = get(client, end_time=iso(BASE + timedelta(seconds=20)), page_size=100).json()

    assert sorted(i["cursor"] for i in body["items"]) == [1, 2]


def test_start_equal_to_end_returns_exact_match(client, seeded):
    moment = iso(BASE + timedelta(seconds=70))

    body = get(client, start_time=moment, end_time=moment).json()

    assert [i["cursor"] for i in body["items"]] == [7]


def test_non_utc_offset_is_converted(client, seeded):
    # 10:01:40 UTC == 15:31:40 +05:30 (cursor 10)
    ist = timezone(timedelta(hours=5, minutes=30))
    moment = (BASE + timedelta(seconds=100)).astimezone(ist)

    body = get(client, start_time=iso(moment), end_time=iso(moment)).json()

    assert [i["cursor"] for i in body["items"]] == [10]


def test_start_after_end_is_422(client):
    response = get(
        client,
        start_time=iso(BASE + timedelta(hours=1)),
        end_time=iso(BASE),
    )

    assert response.status_code == 422


@pytest.mark.parametrize("name", ["start_time", "end_time"])
def test_naive_time_filter_is_422(client, name):
    assert get(client, **{name: "2026-11-19T10:00:00"}).status_code == 422


def test_invalid_time_format_is_422(client):
    assert get(client, start_time="yesterday").status_code == 422


# ---------------------------------------------------------------- filters --

def test_filter_by_machine(client, seeded):
    body = get(client, machine_id="ETCH-002", page_size=100).json()

    assert body["total_count"] == 5
    assert {i["machine_id"] for i in body["items"]} == {"ETCH-002"}


def test_event_code_filter_is_normalized(client, seeded):
    body = get(client, event_code="  temp_high ", page_size=100).json()

    assert body["total_count"] == 13
    assert {i["event_code"] for i in body["items"]} == {"TEMP_HIGH"}


def test_filter_by_severity(client, seeded):
    body = get(client, severity="critical", page_size=100).json()

    assert body["total_count"] == 12
    assert {i["severity"] for i in body["items"]} == {"CRITICAL"}


def test_combined_filters(client, seeded):
    body = get(
        client,
        machine_id="ETCH-001",
        event_code="MOTOR_FAILURE",
        severity="CRITICAL",
        start_time=iso(BASE + timedelta(seconds=50)),
        end_time=iso(BASE + timedelta(seconds=100)),
        page_size=100,
    ).json()

    # even cursors 6,8,10 within 5..10 on ETCH-001
    assert sorted(i["cursor"] for i in body["items"]) == [6, 8, 10]
    assert body["total_count"] == 3
