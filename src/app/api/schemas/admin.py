from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ScheduledJobItem(BaseModel):
    job_key: str
    name: str
    description: str
    enabled: bool
    interval_seconds: int
    status: str
    last_run_at: datetime | None = None
    last_status: str | None = None
    last_duration_ms: int | None = None
    last_summary: str = ""
    last_error: str | None = None
    next_run_at: datetime | None = None
    run_requested_at: datetime | None = None
    updated_at: datetime


class ScheduledJobUpdateRequest(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = Field(default=None, ge=60, le=604800)
