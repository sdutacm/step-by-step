from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.core.logging import log
from app.db.base import utcnow
from app.db.models import (
    OrgMembership,
    Plan,
    PlanMember,
    PlanProblemList,
    Problem,
    ProblemListItem,
    RemoteSession,
    Submission,
)
from app.db.session import async_session_factory
from app.services.progress import recompute_user_problem_progress
from app.services.remote_factory import AdapterFactory, default_adapter_factory, ref_to_key
from app.services.scrape_log import add_scrape_log
from remote.exceptions import RemoteError, SessionExpiredError
from remote.models import (
    CodeforcesProblemRef,
    OpenJudgeProblemRef,
    Platform,
    SDUTProblemRef,
    SubmissionResult,
    Verdict,
)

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
    effective_since = (
        None if is_full or row.last_synced_at is None else row.last_synced_at - timedelta(minutes=5)
    )
    effective_limit = (
        limit
        if limit is not None
        else (
            _FULL_SYNC_LIMIT.get(platform, 2000)
            if is_full
            else _INCREMENTAL_SYNC_LIMIT.get(platform, 300)
        )
    )

    t0 = time.monotonic()
    sync_mode = "全量" if is_full else "增量"
    target = f"user:{user_id} ({row.handle or platform.value})"
    adapter = adapter_factory(platform, session_factory)
    try:
        async with adapter:
            results = await adapter.list_submissions(
                str(user_id),
                since=effective_since,
                limit=effective_limit,
            )
    except SessionExpiredError as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        row.is_valid = False
        row.last_sync_error = str(exc)
        add_scrape_log(
            db,
            category="submission_sync",
            platform=platform.value,
            target=target,
            status="failed",
            duration_ms=elapsed_ms,
            summary=f"{sync_mode}同步失败：会话过期",
            error=str(exc),
            user_id=user_id,
        )
        await db.commit()
        raise AppError(401, "REMOTE_SESSION_EXPIRED", "远程会话已过期，请重新绑定") from exc
    except RemoteError as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        row.last_sync_error = str(exc)
        add_scrape_log(
            db,
            category="submission_sync",
            platform=platform.value,
            target=target,
            status="failed",
            duration_ms=elapsed_ms,
            summary=f"{sync_mode}同步失败",
            error=str(exc),
            user_id=user_id,
        )
        await db.commit()
        raise AppError(502, "REMOTE_SYNC_FAILED", f"同步失败：{exc}") from exc

    # Batch-load known problems and existing submissions for this (user, platform)
    prob_rows = (
        await db.execute(select(Problem).where(Problem.platform == platform.value))
    ).scalars().all()
    prob_by_key = {p.remote_problem_key: p for p in prob_rows}

    existing_subs = (
        await db.execute(
            select(Submission).where(
                Submission.user_id == user_id,
                Submission.platform == platform.value,
            )
        )
    ).scalars().all()
    subs_by_run_id = {s.remote_run_id: s for s in existing_subs}

    now = utcnow()
    synced_count = 0
    touched_problem_ids: set[int] = set()

    for item in results:
        if item.problem is None:
            continue
        try:
            _plat, remote_key = ref_to_key(item.problem)
        except ValueError as exc:
            log.debug("skip submission with unsupported problem ref: {}", exc)
            continue
        prob = prob_by_key.get(remote_key)
        if prob is None:
            prob = _build_problem_from_submission(item, remote_key)
            db.add(prob)
            await db.flush()
            prob_by_key[remote_key] = prob

        existing = subs_by_run_id.get(item.run_id)
        if existing is not None:
            is_final = (
                Verdict(existing.verdict).is_final
                if existing.verdict in Verdict._value2member_map_
                else True
            )
            if is_final and existing.verdict == item.verdict.value:
                continue
            existing.verdict = item.verdict.value
            if item.raw_verdict:
                existing.raw_verdict = item.raw_verdict
            if item.language is not None:
                existing.language = item.language
            if item.time_ms is not None:
                existing.time_ms = item.time_ms
            if item.memory_kb is not None:
                existing.memory_kb = item.memory_kb
            if item.compile_info is not None:
                existing.compile_info = item.compile_info
            if item.url is not None:
                existing.remote_url = item.url
            if item.submitted_at is not None:
                existing.submitted_at = item.submitted_at
            existing.updated_at = now
        else:
            new_sub = Submission(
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
                submitted_at=item.submitted_at or now,
                created_at=now,
                updated_at=now,
            )
            db.add(new_sub)
            subs_by_run_id[item.run_id] = new_sub

        synced_count += 1
        touched_problem_ids.add(prob.id)

    if touched_problem_ids:
        await db.flush()
        for pid in touched_problem_ids:
            await recompute_user_problem_progress(db, user_id=user_id, problem_id=pid)

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    row.is_valid = True
    row.last_synced_at = now
    row.last_sync_error = None
    row.updated_at = now
    add_scrape_log(
        db,
        category="submission_sync",
        platform=platform.value,
        target=target,
        status="success",
        duration_ms=elapsed_ms,
        summary=f"{sync_mode}同步完成：拉取 {len(results)} 条，新增/更新 {synced_count} 条",
        detail={
            "mode": "full" if is_full else "incremental",
            "fetched": len(results),
            "synced": synced_count,
            "touched_problems": len(touched_problem_ids),
        },
        user_id=user_id,
    )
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
    t0 = time.monotonic()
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
            log.warning(
                "plan {} sync skipped user={} platform={}: {} {}",
                plan_id,
                uid,
                plat_str,
                exc.code,
                exc.message,
            )
        except Exception as exc:
            stats.errors.append(f"user={uid} platform={plat_str}: {exc}")
            log.opt(exception=True).warning(
                "plan {} sync failed for user={} platform={}", plan_id, uid, plat_str
            )

    stats.synced_users = len(synced_user_ids)
    plan.last_synced_at = utcnow()
    add_scrape_log(
        db,
        category="plan_sync",
        platform="all",
        target=f"plan:{plan.id} ({plan.title})",
        status="failed" if stats.errors and stats.synced_users == 0 else "success",
        duration_ms=int((time.monotonic() - t0) * 1000),
        summary=(
            f"同步 {stats.synced_users} 人，更新 {stats.synced_submissions} 条"
            + (f"，{len(stats.errors)} 项失败" if stats.errors else "")
        ),
        error="\n".join(stats.errors) if stats.errors else None,
        detail={
            "plan_id": plan.id,
            "synced_users": stats.synced_users,
            "synced_submissions": stats.synced_submissions,
            "error_count": len(stats.errors),
        },
    )
    await db.commit()
    return stats


async def periodic_sync_loop(
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    interval_seconds: float = 900.0,
) -> None:
    """Background loop syncing active plans every 15 minutes."""
    log.info("periodic sync loop started (interval={}s)", interval_seconds)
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
        except Exception:
            log.opt(exception=True).error("periodic plan sync failed")
