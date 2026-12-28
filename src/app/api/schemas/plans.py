from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PlanCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    list_ids: list[int] = Field(min_length=1)
    user_ids: list[int] = Field(default_factory=list)
    include_all_members: bool | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    hide_others_progress: bool = False


class PlanUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    list_ids: list[int] | None = None
    user_ids: list[int] | None = None
    include_all_members: bool | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    hide_others_progress: bool | None = None
    status: Literal["active", "archived"] | None = None


class PlanBoundListSummary(BaseModel):
    list_id: int
    title: str
    item_count: int


class PlanSummaryResponse(BaseModel):
    id: int
    org_id: int
    title: str
    description: str
    start_at: datetime | None
    end_at: datetime | None
    include_all_members: bool = False
    hide_others_progress: bool
    status: str
    last_synced_at: datetime | None
    list_count: int
    member_count: int
    problem_count: int
    solved_pairs: int = 0
    submission_count: int = 0
    pass_rate: float = 0.0
    updated_at: datetime


class PlanDetailResponse(BaseModel):
    id: int
    org_id: int
    title: str
    description: str
    start_at: datetime | None
    end_at: datetime | None
    include_all_members: bool = False
    hide_others_progress: bool
    status: str
    last_synced_at: datetime | None
    lists: list[PlanBoundListSummary]
    member_ids: list[int]
    updated_at: datetime


class MatrixProblemColumn(BaseModel):
    problem_id: int
    list_id: int
    list_title: str
    specialty: str
    topic: str
    platform: str
    source_label: str
    remote_problem_key: str
    title: str
    source_url: str
    solved_count: int = 0
    on_time_count: int = 0
    attempted_count: int = 0


class MatrixMemberRow(BaseModel):
    user_id: int
    sdut_username: str
    display_name: str
    student_id: str
    solved_count: int = 0
    on_time_count: int = 0
    late_count: int = 0
    attempted_count: int = 0


class MatrixCell(BaseModel):
    status: Literal["ac_on_time", "ac_late", "attempted"]
    attempts: int
    first_ac_at: datetime | None = None
    last_verdict: str


class MatrixPlanHeader(BaseModel):
    id: int
    org_id: int
    title: str
    description: str
    start_at: datetime | None
    end_at: datetime | None
    include_all_members: bool = False
    hide_others_progress: bool
    status: str
    last_synced_at: datetime | None
    total_member_count: int


class PlanMatrixResponse(BaseModel):
    plan: MatrixPlanHeader
    problems: list[MatrixProblemColumn]
    members: list[MatrixMemberRow]
    cells: dict[str, MatrixCell]


class SyncTriggerResponse(BaseModel):
    synced_users: int
    synced_submissions: int
    errors: list[str] = Field(default_factory=list)
