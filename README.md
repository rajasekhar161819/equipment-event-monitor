# Scheduled Equipment Event Monitoring API

## 1. Project Overview

The **Scheduled Equipment Event Monitoring API** is a backend service built with FastAPI that periodically retrieves CSV event snapshots from simulated equipment, identifies events matching operator-registered event codes, and stores matching events for further analysis.

The system supports configurable equipment monitoring schedules, asynchronous processing, event filtering, execution history, and cursor-based data retrieval.

The application uses Celery and Redis to process scheduled tasks asynchronously without blocking API requests.

## 2. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Backend programming language |
| FastAPI | REST API development |
| SQLAlchemy 2.x | ORM and database operations |
| PostgreSQL | Persistent data storage |
| Alembic | Database migrations |
| Celery | Background task processing |
| Redis | Celery message broker |
| Celery Beat | Periodic task scheduling |
| Docker Compose | Container orchestration |
| Pytest | Automated testing |

## 3. Architecture

The application follows a modular backend architecture.

### Main Components

- **FastAPI:** Exposes REST endpoints for event-code management, task scheduling, simulator downloads, and processed-event retrieval.
- **PostgreSQL:** Stores scheduled tasks, event-code rules, processed events, and execution history.
- **SQLAlchemy:** Handles ORM operations and database transactions.
- **Alembic:** Manages database schema migrations.
- **Redis:** Acts as the Celery message broker.
- **Celery Beat:** Periodically checks for tasks that are due for execution.
- **Celery Worker:** Downloads simulator snapshots, validates CSV records, matches event codes, and persists matching events.
- **Equipment Simulator:** Generates equipment events and exposes downloadable CSV snapshots through the simulator API.

### Processing Flow

1. An operator registers event codes and their severity levels.
2. The operator creates a monitoring task for a machine with a start time, stop time, and processing interval.
3. Celery Beat periodically triggers the scheduler.
4. The scheduler identifies eligible tasks and dispatches due work to Celery Workers.
5. The worker requests the next simulator snapshot using the machine ID and last successfully processed cursor.
6. The worker downloads and validates the CSV file.
7. Events are matched against currently active event-code rules.
8. Matching events and execution details are stored in PostgreSQL.
9. The task cursor advances only after successful processing and persistence.
10. Operators can retrieve execution history and filtered event records through the APIs.

## 4. Project Structure

The application is organized into separate modules for API endpoints, database models, schemas, and background workers.

```text
equipment-event-monitor/
│
├── app/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   │
│   ├── api/
│   │   └── ...
│   │
│   ├── services/
│   │   └── ...
│   │
│   └── workers/
│       ├── scheduler.py
│       └── tasks.py
│
├── alembic/
│   └── versions/
│
├── snapshots/
│
├── tests/
│
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
├── requirements.txt
├── .env.example
└── README.md
```

*Note: Adjust the directory names above if they differ from the final repository structure.*

## 5. Prerequisites

Install the following before running the application:

- Python 3.12
- Docker Desktop
- Docker Compose
- Git

## 6. Environment Configuration

Create a `.env` file in the project root using `.env.example` as a reference.

Example:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@db:5432/equipment_db
REDIS_URL=redis://redis:6379/0
```

Use the actual environment variable names expected by the application. The credentials above are local development examples only and must not be used in production.

Do not commit real credentials or secrets to the repository.

## 7. Setup and Execution

### Step 1: Clone the repository

```bash
git clone <https://github.com/rajasekhar161819/equipment-event-monitor.git>
cd equipment-event-monitor
```

### Step 2: Build Docker containers

```bash
docker compose build
```

### Step 3: Start the application

```bash
docker compose up -d
```

The Compose environment starts the API, PostgreSQL, Redis, Celery Worker, and Celery Beat services.

### Step 4: Apply database migrations

```bash
docker compose exec api alembic upgrade head
```

To check the current migration revision:

```bash
docker compose exec api alembic current
```

### Step 5: Verify running services

```bash
docker compose ps
```

### Step 6: Access API documentation

Open the following URL:

http://localhost:8000/docs

FastAPI Swagger UI provides interactive documentation for all available endpoints.

## 8. API Endpoints

### Event-Code Management

| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/event-codes` | Register an event code |
| GET | `/v1/event-codes` | Retrieve active event codes |
| DELETE | `/v1/event-codes/{event_code}` | Deactivate an event code |

Example registration:

```json
{
  "event_code": "E1001",
  "event_description": "Equipment temperature threshold exceeded",
  "severity": "WARNING"
}
```

Event codes are normalized by trimming whitespace and converting them to uppercase.

Duplicate active event codes are rejected with `409 Conflict`. Deleting a rule deactivates it while retaining historical event data.

### Task Scheduling

| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/tasks` | Create a monitoring task |
| GET | `/v1/tasks` | Retrieve monitoring tasks |
| GET | `/v1/tasks/{task_id}` | Retrieve a specific task |
| PATCH | `/v1/tasks/{task_id}/pause` | Pause a task |
| PATCH | `/v1/tasks/{task_id}/resume` | Resume a task |
| DELETE | `/v1/tasks/{task_id}` | Soft-delete a task |
| GET | `/v1/tasks/{task_id}/executions` | Retrieve execution history |

Example task creation:

```json
{
  "machine_id": "ETCH-001",
  "start_at": "2026-12-08T08:00:00Z",
  "stop_at": "2026-12-09T08:00:00Z",
  "interval_minutes": 5
}
```

The interval represents the processing cadence in minutes and is anchored to `start_at`.

For example, a task starting at 08:00 with a five-minute interval has due times of 08:00, 08:05, 08:10, and so on.

Task statuses:

- `ACTIVE`
- `PAUSED`
- `COMPLETED`
- `DELETED`

Pausing or deleting a task prevents new executions. Resuming preserves the existing processing cursor.

### Simulator

| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/simulator/download` | Request a CSV snapshot |
| GET | `/v1/simulator/files/{file_name}` | Download a generated CSV snapshot |

Example request:

```json
{
  "machine_id": "ETCH-001",
  "last_processed_cursor": 0
}
```

The simulator returns snapshot metadata containing the machine ID, file name, cursor range, and download URL.

Each snapshot contains at most 500 rows, ordered by cursor.

### Processed Events

| Method | Endpoint | Description |
|---|---|---|
| GET | `/v1/events` | Retrieve filtered and paginated events |

Supported query parameters:

- `machine_id`
- `event_code`
- `severity`
- `start_time`
- `end_time`
- `page`
- `page_size`

Example:

```http
GET /v1/events?machine_id=ETCH-001&event_code=E1001&severity=WARNING&page=1&page_size=20
```

The response includes matching event records, total count, current page, and page size.

## 9. Important Design Decisions

### Cursor-Based Processing

Each equipment event is identified by:

`(machine_id, cursor)`

Cursors increase monotonically for each machine.

The task maintains a `last_processed_cursor` to ensure that subsequent processing requests retrieve only newer records.

The cursor advances only after successful persistence.

### Idempotency

Duplicate event storage is prevented using a database-level unique constraint on the machine ID and cursor combination.

This protects against duplicate Celery deliveries and processing retries.

### Transaction Management

Matching events and cursor advancement are persisted within a database transaction.

If persistence fails, the transaction is rolled back so the cursor does not advance independently of event storage.

### Event-Code Rules

Event codes are normalized before storage and comparison.

Only active event-code rules are used during event processing.

The severity assigned to a matching event is copied from the active rule at processing time. Later changes to a rule do not modify previously stored event severity.

A newly registered rule does not automatically trigger historical backfilling for events already passed by the task cursor.

### UTC DateTime Handling

The application uses UTC consistently for scheduled tasks and event timestamps.

A custom SQLAlchemy `UTCDateTime` type validates timezone-aware datetime inputs, converts values to UTC before persistence, and ensures timezone-aware UTC values when reading them back.

This also provides consistent datetime behavior across database environments.

### Execution History

Each worker execution attempt is tracked in the execution-history table.

The history captures execution status, timestamps, file information, cursor range, downloaded record count, matching event count, and error details when available.

## 10. Scheduling and Background Processing

Celery Beat periodically checks for eligible monitoring tasks.

The configured scheduler polling interval is **10 seconds**.

The scheduler dispatches work to Celery Workers when a task reaches its next due occurrence.

The equipment task's processing interval is independent of the scheduler polling interval.

For example:

- Scheduler polling interval: 10 seconds.
- Equipment processing interval: 5 minutes.
- Task cadence: anchored to the configured `start_at`.

The scheduler avoids dispatching multiple executions for the same due interval by checking existing execution history.

Missed occurrences and overlapping execution behavior should be understood according to the implementation's scheduling and concurrency safeguards.

## 11. Error Handling and Recovery

The application uses validation and database constraints to protect data integrity.

Important behaviors include:

- Invalid or timezone-naive scheduling timestamps are rejected.
- Stop time must be later than start time.
- Processing intervals must be positive.
- Invalid CSV records or failed downloads must not advance the processing cursor.
- Duplicate event delivery must not create duplicate database records.
- Failed worker attempts are tracked in execution history.
- Celery retries are bounded according to the configured retry policy.

*Document the exact retry count and retry delay here based on the final Celery configuration.*

## 12. Running Tests

Install dependencies if running tests outside Docker:

```bash
pip install -r requirements.txt
```

Run the complete test suite:

```bash
pytest -v
```

Run tests with a short summary:

```bash
pytest -q
```

The test suite should validate the following assignment requirements:

1. Simulator cursor progression and snapshot consistency.
2. Event-code normalization, duplicate rejection, deletion, and re-registration.
3. Task creation and datetime validation.
4. Scheduling cadence and due-task dispatch.
5. Pause, resume, and soft-delete behavior.
6. Successful worker processing and execution history.
7. Event matching and severity assignment.
8. Cursor advancement and idempotent processing.
9. Failure handling and cursor preservation.
10. Event filtering, ordering, and pagination.

Tests should use isolated test databases and mock external HTTP calls. Tests requiring a live Redis service should be identified separately as integration tests.

*Only list the test cases as covered if they are actually implemented and passing in the submitted test suite.*

## 13. Assumptions and Known Limitations

- The equipment simulator generates events for configured machine IDs.
- Simulator events and CSV snapshots are maintained using the implemented in-memory/file-based approach.
- If the simulator uses in-memory event generation, its event history resets when the API process restarts.
- The simulator generator runs in the API process; ensure that only one generator is started for each machine.
- The scheduler polls periodically, so execution starts close to the due time rather than at an exact guaranteed timestamp.
- Missed schedule occurrences are handled according to the implemented scheduler policy; they are not intended to create an uncontrolled burst of executions.
- Authentication and authorization are not implemented because they are outside the assignment's required scope.
- Production deployment, distributed locking, and multi-instance simulator coordination are outside the current implementation unless explicitly added.

### Future Improvements

- Add distributed locking to prevent overlapping executions across multiple workers.
- Improve simulator snapshot durability and concurrent file access protection.
- Add structured logging and monitoring.
- Add authentication and role-based authorization.
- Introduce more comprehensive integration and recovery tests.
- Improve operational observability for scheduled tasks and failed executions.

## 14. AI Tools Usage Disclosure

AI assistance was used during development for technical discussions, implementation guidance, code review, debugging, and documentation improvements.

**Areas where AI assistance was used:**

- Discussing the FastAPI, SQLAlchemy, Celery, Redis, and PostgreSQL architecture.
- Reviewing SQLAlchemy model definitions and Alembic migration configuration.
- Troubleshooting database migration and table-creation issues.
- Identifying and correcting a Python datetime arithmetic error in the Celery scheduler by using `timedelta` for interval calculations.
- Reviewing UTC-aware datetime handling and the implementation of a custom SQLAlchemy `UTCDateTime` type.
- Suggesting debugging commands and SQL queries to inspect scheduler execution, database records, and Celery logs.
- Improving README documentation and explaining design trade-offs.

**Changes reviewed and implemented during development:**

- Updated Alembic environment configuration and generated database migrations for the application models.
- Corrected the scheduler's datetime interval calculation to use `timedelta`.
- Added UTC-aware datetime handling to relevant SQLAlchemy model fields.
- Applied migrations and verified PostgreSQL timestamp column types.
- Restarted and inspected Docker Compose services to validate Celery Worker and Beat behavior.
- Used database queries and application logs to investigate cursor progression and execution history.

AI-generated suggestions were treated as development assistance rather than automatically accepted implementation. I reviewed the relevant code, applied changes to the project, and validated behavior through application execution, database inspection, and automated tests.

## 15. Submission

The repository contains the application source code, database models, migrations, Docker Compose configuration, and automated tests.

To run the application locally, follow the setup instructions above.

API documentation is available at:

http://localhost:8000/docs
