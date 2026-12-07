
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class EventCodeCreate(BaseModel):
    event_code: str
    event_description: str | None = None
    severity: Severity = Severity.INFO

    @field_validator("event_code")
    @classmethod
    def normalize_code(cls, value):
        value = value.strip().upper()

        if not value:
            raise ValueError("Event code cannot be empty")

        return value


class EventCodeResponse(BaseModel):
    id: int
    event_code: str
    event_description: str | None
    severity: Severity

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    machine_id: str
    start_at: datetime
    stop_at: datetime
    interval_minutes: int = Field(gt=0)

    @field_validator("start_at", "stop_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timezone information is required")
        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.stop_at <= self.start_at:
            raise ValueError("stop_at must be later than start_at")
        return self


class TaskResponse(BaseModel):
    task_id: int
    machine_id: str
    status: str
    start_at: datetime
    stop_at: datetime
    interval_minutes: int
    last_processed_cursor: int

    model_config = {"from_attributes": True}


class ExecutionResponse(BaseModel):
    execution_id: int
    task_id: int
    status: str
    started_at: datetime
    finished_at: datetime | None
    file_name: str | None
    start_cursor: int | None
    end_cursor: int | None
    records_downloaded: int
    matching_events_stored: int
    error_message: str | None

    model_config = {"from_attributes": True}


class EventResponse(BaseModel):
    event_id: int
    machine_id: str
    cursor: int
    timestamp: datetime
    event_code: str
    severity: str

    model_config = {"from_attributes": True}


class EventListResponse(BaseModel):
    items: list[EventResponse]
    total_count: int
    page: int
    page_size: int
