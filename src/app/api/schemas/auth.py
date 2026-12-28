from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UpdateProfileRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=128)


class OrgSummary(BaseModel):
    org_id: int
    slug: str
    name: str
    role: str
    status: str
    display_name: str
    student_id: str


class RemoteBindingSummary(BaseModel):
    platform: str
    handle: str | None
    auth_mode: str
    is_valid: bool
    last_synced_at: datetime | None


class CurrentUserResponse(BaseModel):
    id: int
    sdut_username: str
    sdut_user_id: int | None
    nickname: str
    avatar_url: str | None
    status: str
    is_superadmin: bool
    last_login_at: datetime | None
    organizations: list[OrgSummary]
    remote_bindings: list[RemoteBindingSummary]


class StepsSyncResponse(BaseModel):
    lists_synced: int
    problems_created: int
    problems_existing: int
    items_synced: int
    duplicates_skipped: int


class ScrapeLogItem(BaseModel):
    id: int
    category: str
    platform: str
    target: str
    status: str
    duration_ms: int | None
    summary: str
    error: str | None
    detail_json: dict[str, Any] | None
    user_id: int | None
    sdut_username: str | None
    created_at: datetime


class ScrapeLogListResponse(BaseModel):
    items: list[ScrapeLogItem]
    total: int
    page: int
    page_size: int
