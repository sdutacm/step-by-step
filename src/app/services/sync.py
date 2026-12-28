from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import (
    OrgMembership,
    Plan,
    PlanMember,
    PlanProblemList,
    Problem,
    ProblemListItem,
    RemoteSession,
)
from app.db.session import async_session_factory
from app.services.progress import upsert_submission_and_progress
from app.services.remote_factory import AdapterFactory, default_adapter_factory, ref_to_key
from remote.exceptions import RemoteError, SessionExpiredError
from remote.models import (
    CodeforcesProblemRef,
    OpenJudgeProblemRef,
    Platform,
    SDUTProblemRef,
    SubmissionResult,
)

logger = logging.getLogger(__name__)

_MANUAL_SYNC_COOLDOWN_SEC = 60.0
_LAST_USER_SYNC_MONO: dict[tuple[int, str], float] = {}

_FULL_SYNC_LIMIT: dict[Platform, int] = {
    Platform.SDUT: 5000,
    Platform.CODEFORCES: 10000,
    Platform.OPENJUDGE: 600,
}
_INCREMENTAL_SYNC_LIMIT: dict[Platform, int] = {
    Platform.SDUT: 500,
    Platform.CODEFORCES: 500,
    Platform.OPENJUDGE: 150,
}


@dataclass
class SyncStats:
    synced_users: int = 0
    synced_submissions: int = 0
    errors: list[str] = field(default_factory=list)


def _build_problem_from_submission(item: SubmissionResult, remote_key: str) -> Problem:
    ref = item.problem
    now = utcnow()
    raw_prob = (item.raw_payload or {}).get("problem")
    raw_prob_dict = raw_prob if isinstance(raw_prob, dict) else {}

    if isinstance(ref, SDUTProblemRef):
        title = str(raw_prob_dict.get("title") or f"SDUT {ref.problem_id}").strip()
        return Problem(
            platform=Platform.SDUT.value,
            remote_problem_key=remote_key,
            source_label="SDUTOJ",
            title=title[:256],
            source_url=f"https://oj.sdutacm.cn/onlinejudge3/problems/{ref.problem_id}",
            statement_status="pending",
            created_at=now,
            updated_at=now,
        )

    if isinstance(ref, OpenJudgeProblemRef):
        return Problem(
            platform=Platform.OPENJUDGE.value,
            remote_problem_key=remote_key,
            source_label="OpenJudge",
            title=f"OpenJudge {ref.problem_id}",
            source_url=f"http://bailian.openjudge.cn/{ref.group}/{ref.problem_id}/",
            statement_status="pending",
            created_at=now,
            updated_at=now,
        )

    if isinstance(ref, CodeforcesProblemRef):
        idx = ref.index.upper()
        is_gym = ref.contest_id >= 100000
        title = str(raw_prob_dict.get("name") or f"{ref.contest_id}{idx}").strip()
        url = (
            f"https://codeforces.com/gym/{ref.contest_id}/problem/{idx}"
            if is_gym
            else f"https://codeforces.com/problemset/problem/{ref.contest_id}/{idx}"
        )
        return Problem(
            platform=Platform.CODEFORCES.value,
            remote_problem_key=remote_key,
            source_label="Gym" if is_gym else "CodeForces",
            title=title[:256],
            source_url=url,
            statement_status="pending",
            created_at=now,
            updated_at=now,
        )

    raise ValueError(f"Unsupported problem ref: {ref!r}")


async def sync_user_platform(
    db: AsyncSession,
    *,
    user_id: int,
    platform: Platform,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    enforce_cooldown: bool = False,
    full: bool = False,
    limit: int | None = None,
) -> int:
    """Pull remote submissions for (user_id, platform) and update submissions & progress."""
    cooldown_key = (user_id, platform.value)
    if enforce_cooldown:
        last = _LAST_USER_SYNC_MONO.get(cooldown_key)
        if last is not None and (time.monotonic() - last) < _MANUAL_SYNC_COOLDOWN_SEC:
            remaining = int(_MANUAL_SYNC_COOLDOWN_SEC - (time.monotonic() - last)) + 1
            raise AppError(
                429,
                "SYNC_COOLDOWN",
                f"{platform.value} 同步过于频繁，请 {remaining} 秒后再试",
                detail={"platform": platform.value, "retry_after": remaining},
            )

    row = (
        await db.execute(
            select(RemoteSession).where(
                RemoteSession.user_id == user_id,
                RemoteSession.platform == platform.value,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(404, "REMOTE_BINDING_NOT_FOUND", "尚未绑定该平台账号")

    is_full = full or row.last_synced_at is None
    effective_since = None if is_full else row.last_synced_at
    effective_limit = (
        limit
        if limit is not None
        else (
            _FULL_SYNC_LIMIT.get(platform, 2000)
            if is_full
            else _INCREMENTAL_SYNC_LIMIT.get(platform, 300)
        )
    )

    adapter = adapter_factory(platform, session_factory)
    try:
        async with adapter:
            results = await adapter.list_submissions(
                str(user_id),
                since=effective_since,
                limit=effective_limit,
            )
    except SessionExpiredError as exc:
        row.is_valid = False
        row.last_sync_error = str(exc)
        await db.commit()
        raise AppError(401, "REMOTE_SESSION_EXPIRED", "远程会话已过期，请重新绑定") from exc
    except RemoteError as exc:
        row.last_sync_error = str(exc)
        await db.commit()
        raise AppError(502, "REMOTE_SYNC_FAILED", f"同步失败：{exc}") from exc

    # Load known problems for this platform to map remote refs -> local problem_id
    prob_rows = (
        await db.execute(select(Problem).where(Problem.platform == platform.value))
    ).scalars().all()
    prob_by_key = {p.remote_problem_key: p for p in prob_rows}

    synced_count = 0
    for item in results:
        if item.problem is None:
            continue
        try:
            _plat, remote_key = ref_to_key(item.problem)
        except ValueError:
            continue
        prob = prob_by_key.get(remote_key)
        if prob is None:
            prob = _build_problem_from_submission(item, remote_key)
            db.add(prob)
            await db.flush()
            prob_by_key[remote_key] = prob
        await upsert_submission_and_progress(
            db,
            user_id=user_id,
            problem_id=prob.id,
            platform=platform.value,
            remote_run_id=item.run_id,
            source="remote_sync",
            verdict=item.verdict.value,
            raw_verdict=item.raw_verdict,
            language=item.language,
            time_ms=item.time_ms,
            memory_kb=item.memory_kb,
            compile_info=item.compile_info,
            remote_url=item.url,
            submitted_at=item.submitted_at,
        )
        synced_count += 1

    now = utcnow()
    row.is_valid = True
    row.last_synced_at = now
    row.last_sync_error = None
    row.updated_at = now
    await db.commit()

    if enforce_cooldown:
        _LAST_USER_SYNC_MONO[cooldown_key] = time.monotonic()
    return synced_count


async def sync_plan_members(
    db: AsyncSession,
    *,
    plan_id: int,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
) -> SyncStats:
    """Sync remote submissions for every bound member x platform in a plan."""
    plan = (await db.execute(select(Plan).where(Plan.id == plan_id))).scalar_one_or_none()
    if plan is None:
        raise AppError(404, "PLAN_NOT_FOUND", "计划不存在")

    if plan.include_all_members:
        member_ids = (
            await db.execute(
                select(OrgMembership.user_id).where(
                    OrgMembership.org_id == plan.org_id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
    else:
        member_ids = (
            await db.execute(select(PlanMember.user_id).where(PlanMember.plan_id == plan_id))
        ).scalars().all()
    if not member_ids:
        plan.last_synced_at = utcnow()
        await db.commit()
        return SyncStats()

    # Determine which platforms appear in this plan's bound problem lists
    platform_strs = (
        await db.execute(
            select(Problem.platform)
            .distinct()
            .join(ProblemListItem, ProblemListItem.problem_id == Problem.id)
            .join(PlanProblemList, PlanProblemList.list_id == ProblemListItem.list_id)
            .where(PlanProblemList.plan_id == plan_id)
        )
    ).scalars().all()

    bound_pairs = (
        await db.execute(
            select(RemoteSession.user_id, RemoteSession.platform).where(
                RemoteSession.user_id.in_(member_ids),
                RemoteSession.platform.in_(platform_strs),
            )
        )
    ).all()

    stats = SyncStats()
    synced_user_ids: set[int] = set()
    for uid, plat_str in bound_pairs:
        try:
            cnt = await sync_user_platform(
                db,
                user_id=uid,
                platform=Platform(plat_str),
                session_factory=session_factory,
                adapter_factory=adapter_factory,
                enforce_cooldown=False,
            )
            stats.synced_submissions += cnt
            synced_user_ids.add(uid)
        except AppError as exc:
            stats.errors.append(f"user={uid} platform={plat_str}: {exc.message}")
        except Exception as exc:
            stats.errors.append(f"user={uid} platform={plat_str}: {exc}")

    stats.synced_users = len(synced_user_ids)
    plan.last_synced_at = utcnow()
    await db.commit()
    return stats


async def periodic_sync_loop(
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    interval_seconds: float = 900.0,
) -> None:
    """Background loop syncing active plans every 15 minutes."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            async with session_factory() as db:
                active_plan_ids = (
                    await db.execute(select(Plan.id).where(Plan.status == "active"))
                ).scalars().all()
            for pid in active_plan_ids:
                async with session_factory() as db:
                    await sync_plan_members(
                        db,
                        plan_id=pid,
                        session_factory=session_factory,
                        adapter_factory=adapter_factory,
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Periodic plan sync failed: %s", exc)
