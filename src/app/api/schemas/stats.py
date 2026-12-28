from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class PlatformStatItem(BaseModel):
    platform: str
    problem_count: int
    submission_count: int
    ac_count: int


class DailySubmissionPoint(BaseModel):
    date: str
    total: int
    ac: int


class VerdictStatItem(BaseModel):
    verdict: str
    count: int


class PublicStatsOverviewResponse(BaseModel):
    total_users: int
    total_organizations: int
    total_problems: int
    total_problem_lists: int
    total_plans: int
    total_submissions: int
    total_ac_submissions: int
    total_time_ms: int
    total_memory_kb: int
    total_solved_pairs: int
    active_users_7d: int
    submissions_7d: int
    submissions_30d: int
    platforms: list[PlatformStatItem]
    daily_submissions: list[DailySubmissionPoint]
    verdicts: list[VerdictStatItem]
    generated_at: datetime
