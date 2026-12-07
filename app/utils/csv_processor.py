
import csv
import io

from datetime import datetime


REQUIRED_COLUMNS = {
    "cursor",
    "timestamp",
    "event_code",
}


def parse_csv(content: str):

    reader = csv.DictReader(io.StringIO(content))

    if not reader.fieldnames:
        raise ValueError("CSV header is missing")

    if set(reader.fieldnames) != REQUIRED_COLUMNS:
        raise ValueError("Invalid CSV columns")

    events = []
    previous_cursor = None

    for row in reader:

        cursor = int(row["cursor"])

        if cursor <= 0:
            raise ValueError("Invalid cursor")

        if (
            previous_cursor is not None
            and cursor <= previous_cursor
        ):
            raise ValueError("Cursors must increase")

        timestamp = datetime.fromisoformat(
            row["timestamp"].replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            raise ValueError("Timestamp must include timezone")

        event_code = row["event_code"].strip().upper()

        if not event_code:
            raise ValueError("Event code cannot be empty")

        events.append({
            "cursor": cursor,
            "timestamp": timestamp,
            "event_code": event_code,
        })

        previous_cursor = cursor

    return events
