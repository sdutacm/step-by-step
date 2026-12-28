from __future__ import annotations

import asyncio
import time
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.stats import (
    DailySubmissionPoint,
    PlatformStatItem,
    PublicStatsOverviewResponse,
    VerdictStatItem,
)
from app.db.base import utcnow
from app.db.models import (
    Organization,
    Plan,
    Problem,
    ProblemList,
    Submission,
    User,
    UserProblemProgress,
)
from app.db.session import get_db

router = APIRouter(prefix="/stats", tags=["stats"])

_STATS_TTL_SECONDS = 60.0
_cached_overview: tuple[float, PublicStatsOverviewResponse] | None = None
_stats_lock = asyncio.Lock()


def clear_stats_cache() -> None:
    """Clear the in-memory public stats cache (primarily for tests)."""
    global _cached_overview
    _cached_overview = None


async def _compute_overview(db: AsyncSession) -> PublicStatsOverviewResponse:
    now = utcnow()
    cutoff_7d = now - timedelta(days=7)
    cutoff_30d = now - timedelta(days=29)
    cutoff_30d_start = cutoff_30d.replace(hour=0, minute=0, second=0, microsecond=0)

    total_users = (
        await db.execute(select(func.count(User.id)).where(User.status == "active"))
    ).scalar_one()
    total_organizations = (
        await db.execute(
            select(func.count(Organization.id)).where(Organization.is_active.is_(True))
        )
    ).scalar_one()
    total_problems = (await db.execute(select(func.count(Problem.id)))).scalar_one()
    total_problem_lists = (await db.execute(select(func.count(ProblemList.id)))).scalar_one()
    total_plans = (await db.execute(select(func.count(Plan.id)))).scalar_one()
    total_submissions, total_time_ms, total_memory_kb = (
        await db.execute(
            select(
                func.count(Submission.id),
                func.coalesce(func.sum(Submission.time_ms), 0),
                func.coalesce(func.sum(Submission.memory_kb), 0),
            )
        )
    ).one()
    total_ac_submissions = (
        await db.execute(select(func.count(Submission.id)).where(Submission.verdict == "AC"))
    ).scalar_one()
    total_solved_pairs = (
        await db.execute(
            select(func.count()).select_from(UserProblemProgress).where(
                UserProblemProgress.is_solved.is_(True)
            )
        )
    ).scalar_one()

    active_users_7d = (
        await db.execute(
            select(func.count(func.distinct(Submission.user_id))).where(
                Submission.submitted_at >= cutoff_7d
            )
        )
    ).scalar_one()
    submissions_7d = (
        await db.execute(
            select(func.count(Submission.id)).where(Submission.submitted_at >= cutoff_7d)
        )
    ).scalar_one()
    submissions_30d = (
        await db.execute(
            select(func.count(Submission.id)).where(Submission.submitted_at >= cutoff_30d_start)
        )
    ).scalar_one()

    # Platform breakdown
    prob_by_platform = dict(
        (
            await db.execute(
                select(Problem.platform, func.count(Problem.id)).group_by(Problem.platform)
            )
        ).all()
    )
    sub_by_platform_rows = (
        await db.execute(
            select(
                Submission.platform,
                func.count(Submission.id),
                func.sum(case((Submission.verdict == "AC", 1), else_=0)),
            ).group_by(Submission.platform)
        )
    ).all()
    sub_by_platform = {
        str(platform): (int(total or 0), int(ac or 0))
        for platform, total, ac in sub_by_platform_rows
    }
    all_platforms = sorted(set(prob_by_platform.keys()) | set(sub_by_platform.keys()))
    platforms = [
        PlatformStatItem(
            platform=plat,
            problem_count=int(prob_by_platform.get(plat, 0)),
            submission_count=sub_by_platform.get(plat, (0, 0))[0],
            ac_count=sub_by_platform.get(plat, (0, 0))[1],
        )
        for plat in all_platforms
    ]
    platforms.sort(key=lambda item: (-item.submission_count, -item.problem_count, item.platform))

    # Daily submissions over the last 30 days (UTC date buckets)
    day_expr = func.date(Submission.submitted_at)
    daily_rows = (
        await db.execute(
            select(
                day_expr,
                func.count(Submission.id),
                func.sum(case((Submission.verdict == "AC", 1), else_=0)),
            )
            .where(Submission.submitted_at >= cutoff_30d_start)
            .group_by(day_expr)
            .order_by(day_expr.asc())
        )
    ).all()
    daily_map: dict[str, tuple[int, int]] = {
        str(day)[:10]: (int(total or 0), int(ac or 0)) for day, total, ac in daily_rows if day
    }
    daily_submissions: list[DailySubmissionPoint] = []
    for offset in range(30):
        day_str = (cutoff_30d_start + timedelta(days=offset)).strftime("%Y-%m-%d")
        total, ac = daily_map.get(day_str, (0, 0))
        daily_submissions.append(DailySubmissionPoint(date=day_str, total=total, ac=ac))

    # Verdict distribution
    verdict_rows = (
        await db.execute(
            select(Submission.verdict, func.count(Submission.id))
            .group_by(Submission.verdict)
            .order_by(func.count(Submission.id).desc(), Submission.verdict.asc())
        )
    ).all()
    verdicts = [VerdictStatItem(verdict=str(v), count=int(c)) for v, c in verdict_rows]

    return PublicStatsOverviewResponse(
        total_users=int(total_users),
        total_organizations=int(total_organizations),
        total_problems=int(total_problems),
        total_problem_lists=int(total_problem_lists),
        total_plans=int(total_plans),
        total_submissions=int(total_submissions),
        total_ac_submissions=int(total_ac_submissions),
        total_time_ms=int(total_time_ms),
        total_memory_kb=int(total_memory_kb),
        total_solved_pairs=int(total_solved_pairs),
        active_users_7d=int(active_users_7d),
        submissions_7d=int(submissions_7d),
        submissions_30d=int(submissions_30d),
        platforms=platforms,
        daily_submissions=daily_submissions,
        verdicts=verdicts,
        generated_at=now,
    )


@router.get("/overview", response_model=PublicStatsOverviewResponse)
async def get_public_stats_overview(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicStatsOverviewResponse:
    """Public site-wide aggregated statistics (no authentication required)."""
    global _cached_overview
    now_mono = time.monotonic()
    if _cached_overview is not None and _cached_overview[0] > now_mono:
        return _cached_overview[1]

    async with _stats_lock:
        now_mono = time.monotonic()
        if _cached_overview is not None and _cached_overview[0] > now_mono:
            return _cached_overview[1]
        overview = await _compute_overview(db)
        _cached_overview = (time.monotonic() + _STATS_TTL_SECONDS, overview)
        return overview
