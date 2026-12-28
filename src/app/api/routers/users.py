from __future__ import annotations

import time
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_user
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.api.schemas.users import (
    CFProfileStats,
    CFRatingPoint,
    HeatmapDayItem,
    ProfileBindingItem,
    ProfileOrgItem,
    ProfileRecentSubmission,
    UserProfileResponse,
)
from app.core.errors import AppError
from app.core.logging import log
from app.db.models import (
    Organization,
    OrgMembership,
    Problem,
    RemoteSession,
    Submission,
    User,
    UserProblemProgress,
)
from app.db.session import get_db
from app.services.remote_factory import AdapterFactory
from remote.models import Platform, Verdict
from remote.platforms.codeforces import CodeforcesAdapter

router = APIRouter(prefix="/users", tags=["users"])

_CN_TZ = timezone(timedelta(hours=8))
_SDUT_AVATAR_CDN = "https://cdn.sdutacm.cn/oj/image/avatars"
_CF_RATING_CACHE_TTL = 1800.0
_CF_RATING_CACHE: dict[tuple[int, str], tuple[float, CFProfileStats]] = {}


def _cf_stats_from_raw(raw: dict[str, object], fallback_handle: str) -> CFProfileStats:
    points: list[CFRatingPoint] = []
    history = raw.get("history")
    if isinstance(history, list):
        for item in history:
            if not isinstance(item, dict):
                continue
            ts = item.get("ratingUpdateTimeSeconds")
            if ts is None:
                continue
            points.append(
                CFRatingPoint(
                    contest_id=int(item.get("contestId") or 0),
                    contest_name=str(item.get("contestName") or ""),
                    rank=int(item.get("rank") or 0),
                    old_rating=int(item.get("oldRating") or 0),
                    new_rating=int(item.get("newRating") or 0),
                    updated_at=datetime.fromtimestamp(int(ts), tz=UTC),
                )
            )
    return CFProfileStats(
        handle=str(raw.get("handle") or fallback_handle),
        rating=int(raw["rating"]) if raw.get("rating") is not None else None,
        max_rating=int(raw["max_rating"]) if raw.get("max_rating") is not None else None,
        rank=str(raw["rank"]) if raw.get("rank") else None,
        max_rank=str(raw["max_rank"]) if raw.get("max_rank") else None,
        history=points,
    )


def resolve_sdut_avatar_url(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    if val.startswith(("http://", "https://")):
        return val
    return f"{_SDUT_AVATAR_CDN}/{val.lstrip('/')}"


def _compute_streaks(active_dates: set[date], today: date) -> tuple[int, int]:
    if not active_dates:
        return 0, 0
    sorted_days = sorted(active_dates)
    longest = 1
    run = 1
    for i in range(1, len(sorted_days)):
        if (sorted_days[i] - sorted_days[i - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    current = 0
    cursor = today if today in active_dates else (today - timedelta(days=1))
    while cursor in active_dates:
        current += 1
        cursor -= timedelta(days=1)
    return current, longest


async def _fetch_cf_profile_cached(
    user_id: int,
    handle: str,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    adapter_factory: AdapterFactory,
) -> CFProfileStats | None:
    cache_key = (user_id, handle)
    cached = _CF_RATING_CACHE.get(cache_key)
    now_mono = time.monotonic()
    if cached is not None and (now_mono - cached[0]) < _CF_RATING_CACHE_TTL:
        return cached[1]

    try:
        adapter = adapter_factory(Platform.CODEFORCES, session_factory)
        if not isinstance(adapter, CodeforcesAdapter):
            return None
        async with adapter:
            raw = await adapter.get_user_rating_profile(str(user_id))
    except Exception:
        log.opt(exception=True).warning(
            "failed to fetch CF rating profile for user {}; falling back to cache", user_id
        )
        return cached[1] if cached is not None else None

    stats = _cf_stats_from_raw(raw, handle)
    _CF_RATING_CACHE[cache_key] = (now_mono, stats)
    return stats


@router.get("/{identifier}/profile", response_model=UserProfileResponse)
async def get_user_profile(
    identifier: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    year: int | None = Query(default=None, ge=2000, le=2100),
) -> UserProfileResponse:
    target = (
        await db.execute(select(User).where(User.sdut_username == identifier.strip()))
    ).scalar_one_or_none()
    if target is None and identifier.isdigit():
        target = (
            await db.execute(select(User).where(User.id == int(identifier)))
        ).scalar_one_or_none()
    if target is None:
        raise AppError(404, "USER_NOT_FOUND", "用户不存在")

    # Visibility check: self, superadmin, or shares an active organization
    if not current_user.is_superadmin and current_user.id != target.id:
        my_org_ids = set(
            (
                await db.execute(
                    select(OrgMembership.org_id).where(
                        OrgMembership.user_id == current_user.id,
                        OrgMembership.status == "active",
                    )
                )
            ).scalars().all()
        )
        shared = (
            (
                await db.execute(
                    select(OrgMembership.id).where(
                        OrgMembership.org_id.in_(my_org_ids),
                        OrgMembership.user_id == target.id,
                        OrgMembership.status == "active",
                    )
                )
            ).first()
            if my_org_ids
            else None
        )
        if shared is None:
            raise AppError(403, "PROFILE_ACCESS_DENIED", "无权查看该用户的个人主页")

    # Organizations (for non-self non-superadmin, only show shared orgs)
    org_stmt = (
        select(OrgMembership, Organization)
        .join(Organization, Organization.id == OrgMembership.org_id)
        .where(
            OrgMembership.user_id == target.id,
            OrgMembership.status == "active",
            Organization.is_active.is_(True),
        )
        .order_by(Organization.id.asc())
    )
    org_rows = (await db.execute(org_stmt)).all()
    if not current_user.is_superadmin and current_user.id != target.id:
        my_orgs = set(
            (
                await db.execute(
                    select(OrgMembership.org_id).where(
                        OrgMembership.user_id == current_user.id,
                        OrgMembership.status == "active",
                    )
                )
            ).scalars().all()
        )
        org_rows = [(m, o) for m, o in org_rows if o.id in my_orgs]

    orgs = [
        ProfileOrgItem(
            org_id=o.id,
            slug=o.slug,
            name=o.name,
            role=m.role,
            display_name=m.display_name,
            student_id=m.student_id,
        )
        for m, o in org_rows
    ]

    # Remote bindings (public handles only)
    binding_rows = (
        await db.execute(
            select(RemoteSession)
            .where(RemoteSession.user_id == target.id)
            .order_by(RemoteSession.platform.asc())
        )
    ).scalars().all()
    bindings = [
        ProfileBindingItem(platform=b.platform, handle=b.handle, is_valid=b.is_valid)
        for b in binding_rows
    ]

    # Solved counts by platform
    solved_rows = (
        await db.execute(
            select(Problem.platform, func.count(UserProblemProgress.problem_id))
            .join(Problem, Problem.id == UserProblemProgress.problem_id)
            .where(
                UserProblemProgress.user_id == target.id,
                UserProblemProgress.is_solved.is_(True),
            )
            .group_by(Problem.platform)
        )
    ).all()
    solved_by_platform = {plat: int(cnt) for plat, cnt in solved_rows}
    total_solved = sum(solved_by_platform.values())

    # All submission timestamps + verdicts for heatmap, streaks & available years
    sub_rows = (
        await db.execute(
            select(Submission.submitted_at, Submission.verdict).where(
                Submission.user_id == target.id
            )
        )
    ).all()
    total_submissions = len(sub_rows)

    today_cn = datetime.now(_CN_TZ).date()
    if year is not None:
        range_start = date(year, 1, 1)
        range_end = date(year, 12, 31)
    else:
        range_end = today_cn
        range_start = today_cn - timedelta(days=364)

    all_active_dates: set[date] = set()
    years_set: set[int] = set()
    day_counts: dict[date, list[int]] = defaultdict(lambda: [0, 0])  # [total, ac]

    for sub_dt, verdict in sub_rows:
        if sub_dt is None:
            continue
        aware = (
            sub_dt.astimezone(_CN_TZ)
            if sub_dt.tzinfo
            else sub_dt.replace(tzinfo=UTC).astimezone(_CN_TZ)
        )
        d = aware.date()
        all_active_dates.add(d)
        years_set.add(d.year)
        if range_start <= d <= range_end:
            day_counts[d][0] += 1
            if verdict == Verdict.AC.value:
                day_counts[d][1] += 1

    current_streak, longest_streak = _compute_streaks(all_active_dates, today_cn)
    heatmap_days = [
        HeatmapDayItem(date=d.isoformat(), count=vals[0], ac_count=vals[1])
        for d, vals in sorted(day_counts.items())
    ]
    available_years = sorted(years_set, reverse=True)

    # Recent 15 submissions
    recent_rows = (
        await db.execute(
            select(Submission, Problem)
            .join(Problem, Problem.id == Submission.problem_id)
            .where(Submission.user_id == target.id)
            .order_by(Submission.submitted_at.desc(), Submission.id.desc())
            .limit(15)
        )
    ).all()
    recent_submissions = [
        ProfileRecentSubmission(
            id=sub.id,
            problem_id=prob.id,
            platform=prob.platform,
            source_label=prob.source_label,
            remote_problem_key=prob.remote_problem_key,
            problem_title=prob.title,
            verdict=sub.verdict,
            language=sub.language,
            submitted_at=sub.submitted_at,
        )
        for sub, prob in recent_rows
    ]

    # Optional Codeforces rating & history if user has bound CF API
    cf_binding = next(
        (b for b in binding_rows if b.platform == Platform.CODEFORCES.value and b.is_valid),
        None,
    )
    cf_stats: CFProfileStats | None = None
    if cf_binding is not None and cf_binding.handle:
        cf_stats = await _fetch_cf_profile_cached(
            target.id,
            cf_binding.handle,
            session_factory=session_factory,
            adapter_factory=adapter_factory,
        )

    return UserProfileResponse(
        id=target.id,
        sdut_username=target.sdut_username,
        sdut_user_id=target.sdut_user_id,
        nickname=target.nickname or target.sdut_username,
        avatar_url=resolve_sdut_avatar_url(target.avatar_url),
        status=target.status,
        last_login_at=target.last_login_at,
        created_at=target.created_at,
        organizations=orgs,
        bindings=bindings,
        total_solved=total_solved,
        total_submissions=total_submissions,
        solved_by_platform=solved_by_platform,
        active_days=len(day_counts),
        current_streak=current_streak,
        longest_streak=longest_streak,
        heatmap_start=range_start.isoformat(),
        heatmap_end=range_end.isoformat(),
        available_years=available_years,
        heatmap_days=heatmap_days,
        recent_submissions=recent_submissions,
        codeforces=cf_stats,
    )
