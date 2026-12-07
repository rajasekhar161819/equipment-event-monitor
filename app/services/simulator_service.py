
import csv
import io
import random
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock

from app.config import settings


MACHINES = ["ETCH-001", "ETCH-002"]

EVENT_CODES = [
    "TEMP_HIGH",
    "MOTOR_FAILURE",
    "PRESSURE_LOW",
    "VIBRATION_HIGH",
    "UNKNOWN_NOISE",
]

SNAPSHOT_DIR = Path("snapshots")
SNAPSHOT_DIR.mkdir(exist_ok=True)


class MachineSimulator:

    def __init__(self):
        self.cursors = {machine: 0 for machine in MACHINES}
        self.events = {machine: [] for machine in MACHINES}
        self.lock = Lock()

    def generate_event(self, machine_id):
        self.cursors[machine_id] += 1

        event = {
            "cursor": self.cursors[machine_id],
            "timestamp": datetime.now(timezone.utc),
            "event_code": random.choice(EVENT_CODES),
        }

        self.events[machine_id].append(event)

    def generate_all(self):
        with self.lock:
            for machine in MACHINES:
                self.generate_event(machine)

    def create_snapshot(self, machine_id, last_cursor):
        with self.lock:
            if machine_id not in MACHINES:
                raise ValueError("Unknown machine")

            rows = [
                event
                for event in self.events[machine_id]
                if event["cursor"] > last_cursor
            ][:settings.simulator_max_rows]

            if not rows:
                return None

            start = rows[0]["cursor"]
            end = rows[-1]["cursor"]

            file_name = f"{machine_id}_{start}_{end}.csv"
            file_path = SNAPSHOT_DIR / file_name

            # Create an immutable snapshot.
            if not file_path.exists():
                buffer = io.StringIO()
                writer = csv.DictWriter(
                    buffer,
                    fieldnames=["cursor", "timestamp", "event_code"],
                )

                writer.writeheader()

                for row in rows:
                    writer.writerow({
                        "cursor": row["cursor"],
                        "timestamp": row["timestamp"].isoformat(),
                        "event_code": row["event_code"],
                    })

                file_path.write_text(buffer.getvalue(), encoding="utf-8")

            return {
                "machine_id": machine_id,
                "file_name": file_name,
                "start_cursor": start,
                "end_cursor": end,
                "download_url": f"/v1/simulator/files/{file_name}",
            }


simulator = MachineSimulator()
