from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProfileOrgItem(BaseModel):
    org_id: int
    slug: str
    name: str
    role: str
    display_name: str
    student_id: str


class ProfileBindingItem(BaseModel):
    platform: str
    handle: str | None
    is_valid: bool


class HeatmapDayItem(BaseModel):
    date: str
    count: int
    ac_count: int


class ProfileRecentSubmission(BaseModel):
    id: int
    problem_id: int
    platform: str
    source_label: str
    remote_problem_key: str
    problem_title: str
    verdict: str
    language: str | None
    submitted_at: datetime


class CFRatingPoint(BaseModel):
    contest_id: int
    contest_name: str
    rank: int
    old_rating: int
    new_rating: int
    updated_at: datetime


class CFProfileStats(BaseModel):
    handle: str
    rating: int | None = None
    max_rating: int | None = None
    rank: str | None = None
    max_rank: str | None = None
    history: list[CFRatingPoint] = Field(default_factory=list)


class UserProfileResponse(BaseModel):
    id: int
    sdut_username: str
    sdut_user_id: int | None
    nickname: str
    avatar_url: str | None
    status: str
    last_login_at: datetime | None
    created_at: datetime
    organizations: list[ProfileOrgItem] = Field(default_factory=list)
    bindings: list[ProfileBindingItem] = Field(default_factory=list)
    total_solved: int = 0
    total_submissions: int = 0
    solved_by_platform: dict[str, int] = Field(default_factory=dict)
    active_days: int = 0
    current_streak: int = 0
    longest_streak: int = 0
    heatmap_start: str
    heatmap_end: str
    available_years: list[int] = Field(default_factory=list)
    heatmap_days: list[HeatmapDayItem] = Field(default_factory=list)
    recent_submissions: list[ProfileRecentSubmission] = Field(default_factory=list)
    codeforces: CFProfileStats | None = None
