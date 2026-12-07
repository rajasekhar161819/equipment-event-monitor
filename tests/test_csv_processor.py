
import pytest

from app.utils.csv_processor import parse_csv


def test_valid_csv():

    content = """cursor,timestamp,event_code
1,2026-12-05T10:00:00Z,TEMP_HIGH
2,2026-12-05T10:00:03Z,MOTOR_FAILURE
"""

    events = parse_csv(content)

    assert len(events) == 2
    assert events[0]["cursor"] == 1
    assert events[1]["event_code"] == "MOTOR_FAILURE"


def test_invalid_csv_cursor():

    content = """cursor,timestamp,event_code
2,2026-12-05T10:00:00Z,TEMP_HIGH
1,2026-12-05T10:00:03Z,MOTOR_FAILURE
"""

    with pytest.raises(ValueError):
        parse_csv(content)


def test_invalid_timestamp():

    content = """cursor,timestamp,event_code
1,invalid,TEMP_HIGH
"""

    with pytest.raises(ValueError):
        parse_csv(content)
