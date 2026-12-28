from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SampleCaseSchema(BaseModel):
    input: str
    output: str


class ProblemStatementSchema(BaseModel):
    description_html: str = ""
    input_html: str = ""
    output_html: str = ""
    samples: list[SampleCaseSchema] = Field(default_factory=list)
    hint_html: str = ""


class LanguageOptionSchema(BaseModel):
    id: str
    name: str
    compiler: str | None = None


class ProblemDetailResponse(BaseModel):
    id: int
    platform: str
    source_label: str
    remote_problem_key: str
    title: str
    source_url: str
    supports_direct_submit: bool
    time_limit_ms: int | None
    memory_limit_kb: int | None
    statement_status: str
    statement_error: str | None
    statement_fetched_at: datetime | None
    statement: ProblemStatementSchema | None


class RemoteBindingDetailResponse(BaseModel):
    platform: str
    label: str
    supports_direct_submit: bool
    auth_modes: list[str]
    is_bound: bool
    handle: str | None = None
    auth_mode: str | None = None
    is_valid: bool = False
    last_synced_at: datetime | None = None
    last_sync_error: str | None = None


class BindRemoteAccountRequest(BaseModel):
    auth_mode: Literal["password", "cookie", "cf_api"]
    username: str | None = None
    password: str | None = None
    persist_credentials: bool = True
    raw_curl: str | None = None
    cookies: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    handle: str | None = None
    api_key: str | None = None
    api_secret: str | None = None


class SubmissionCreateRequest(BaseModel):
    problem_id: int
    language_id: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=200_000)


class SubmissionResponse(BaseModel):
    id: int
    user_id: int
    problem_id: int
    platform: str
    remote_run_id: str
    source: str
    verdict: str
    raw_verdict: str
    language: str | None
    time_ms: int | None
    memory_kb: int | None
    compile_info: str | None
    remote_url: str | None
    submitted_at: datetime
    can_view_code: bool = False
    code: str | None = None


class SubmissionFeedItem(BaseModel):
    id: int
    user_id: int
    sdut_username: str
    display_name: str
    student_id: str
    problem_id: int
    platform: str
    source_label: str
    remote_problem_key: str
    problem_title: str
    remote_run_id: str
    source: str
    verdict: str
    raw_verdict: str
    language: str | None
    time_ms: int | None
    memory_kb: int | None
    remote_url: str | None
    submitted_at: datetime
    can_view_code: bool = False


class SubmissionFeedResponse(BaseModel):
    items: list[SubmissionFeedItem]
    page_size: int
    next_cursor: str | None = None
    has_more: bool = False
