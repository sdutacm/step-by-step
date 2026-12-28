from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.routers.users import resolve_sdut_avatar_url
from app.config import settings
from app.core.logging import log
from app.db.base import utcnow
from app.db.models import Problem, ScheduledJob, Submission, User
from app.db.session import async_session_factory
from app.services.progress import recompute_user_problem_progress
from app.services.remote_factory import AdapterFactory, default_adapter_factory, ref_to_key
from app.services.scrape_log import add_scrape_log
from app.services.sync import _build_problem_from_submission
from remote.exceptions import SessionExpiredError
from remote.models import Platform, Verdict
from remote.platforms.sdut import SDUTAdapter

JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC = "sdut_global_submissions_sync"

_JOB_LEASE_SECONDS = 600
_INCREMENTAL_FETCH_LIMIT = 2000
_INCREMENTAL_OVERLAP = 50

# In-memory crawler cookies for the dedicated SDUTOJ account (auto re-logged on expiry).
_CRAWLER_COOKIES: dict[str, str] = {}


@dataclass(frozen=True)
class DefaultJobSpec:
    job_key: str
    name: str
    description: str
    interval_seconds: int
    enabled: bool = True


DEFAULT_JOB_SPECS: tuple[DefaultJobSpec, ...] = (
    DefaultJobSpec(
        job_key=JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC,
        name="SDUTOJ 全站提交同步",
        description=(
            "使用爬虫账号全局分页拉取 SDUTOJ 最新提交记录，自动补齐影子用户与题目占位"
            "并更新做题进度（CF / OpenJudge 仅按需或手动同步）。"
        ),
        interval_seconds=60,
    ),
)
_VALID_JOB_KEYS: frozenset[str] = frozenset(spec.job_key for spec in DEFAULT_JOB_SPECS)


def clear_crawler_session_cache() -> None:
    """Clear in-memory crawler cookies (primarily for tests)."""
    _CRAWLER_COOKIES.clear()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


async def ensure_default_jobs(db: AsyncSession) -> list[ScheduledJob]:
    """Idempotently ensure built-in scheduled jobs exist and remove retired jobs."""
    existing = (await db.execute(select(ScheduledJob))).scalars().all()
    existing_keys = {job.job_key for job in existing}
    now = utcnow()
    changed = False

    retired_keys = existing_keys - _VALID_JOB_KEYS
    if retired_keys:
        await db.execute(delete(ScheduledJob).where(ScheduledJob.job_key.in_(retired_keys)))
        changed = True

    for spec in DEFAULT_JOB_SPECS:
        if spec.job_key not in existing_keys:
            db.add(
                ScheduledJob(
                    job_key=spec.job_key,
                    name=spec.name,
                    description=spec.description,
                    enabled=spec.enabled,
                    interval_seconds=spec.interval_seconds,
                    status="idle",
                    next_run_at=now + timedelta(seconds=spec.interval_seconds),
                    updated_at=now,
                )
            )
            changed = True

    if changed:
        await db.commit()

    order_map = {spec.job_key: idx for idx, spec in enumerate(DEFAULT_JOB_SPECS)}
    rows = (await db.execute(select(ScheduledJob))).scalars().all()
    return sorted(rows, key=lambda j: (order_map.get(j.job_key, 999), j.job_key))


async def _fetch_sdut_global_with_relogin(
    adapter: SDUTAdapter,
    *,
    username: str,
    password: str,
    stop_at_id: int | None,
    limit: int,
) -> list[Any]:
    if not _CRAWLER_COOKIES:
        _CRAWLER_COOKIES.update(await adapter.login_crawler(username, password))

    try:
        return await adapter.list_global_submissions(
            cookies=_CRAWLER_COOKIES,
            stop_at_id=stop_at_id,
            limit=limit,
            overlap=_INCREMENTAL_OVERLAP,
        )
    except SessionExpiredError:
        log.warning("SDUT crawler session expired; re-logging in")
        _CRAWLER_COOKIES.clear()
        _CRAWLER_COOKIES.update(await adapter.login_crawler(username, password))
        return await adapter.list_global_submissions(
            cookies=_CRAWLER_COOKIES,
            stop_at_id=stop_at_id,
            limit=limit,
            overlap=_INCREMENTAL_OVERLAP,
        )


async def run_sdut_global_submissions_sync(
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    cursor_json: dict[str, Any] | None = None,
) -> tuple[str, str | None, dict[str, Any] | None]:
    username = settings.sdut_crawler_username.strip()
    password = settings.sdut_crawler_password
    if not username or not password:
        msg = "未配置 SDUT_CRAWLER_USERNAME / SDUT_CRAWLER_PASSWORD，跳过全局同步"
        return msg, msg, cursor_json

    last_sol_id: int | None = None
    if isinstance(cursor_json, dict) and cursor_json.get("last_solution_id") is not None:
        try:
            last_sol_id = int(cursor_json["last_solution_id"])
        except (TypeError, ValueError):
            last_sol_id = None

    fetch_limit = (
        max(1, settings.sdut_crawler_initial_limit)
        if last_sol_id is None
        else _INCREMENTAL_FETCH_LIMIT
    )
    mode_label = "首次回溯" if last_sol_id is None else "增量"
    t0 = time.monotonic()

    adapter = adapter_factory(Platform.SDUT, session_factory)
    if not isinstance(adapter, SDUTAdapter):
        raise RuntimeError("SDUT adapter is not an SDUTAdapter instance")

    async with adapter:
        results = await _fetch_sdut_global_with_relogin(
            adapter,
            username=username,
            password=password,
            stop_at_id=last_sol_id,
            limit=fetch_limit,
        )

    if not results:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        summary = f"{mode_label}同步完成：无新提交"
        async with session_factory() as db:
            add_scrape_log(
                db,
                category="sdut_global_sync",
                platform=Platform.SDUT.value,
                target=f"cursor:{last_sol_id or 0}",
                status="success",
                duration_ms=elapsed_ms,
                summary=summary,
                detail={"mode": mode_label, "fetched": 0, "synced": 0},
            )
            await db.commit()
        return summary, None, cursor_json

    max_seen_id = last_sol_id or 0
    for item in results:
        try:
            sol_int = int(item.run_id)
            if sol_int > max_seen_id:
                max_seen_id = sol_int
        except ValueError:
            pass

    now = utcnow()
    created_users = 0
    created_problems = 0
    synced_count = 0
    touched_pairs: set[tuple[int, int]] = set()

    async with session_factory() as db:
        # Preload existing users, SDUT problems, and existing submissions for these run_ids
        user_rows = (await db.execute(select(User))).scalars().all()
        user_by_sdut_id: dict[int, User] = {
            u.sdut_user_id: u for u in user_rows if u.sdut_user_id is not None
        }
        user_by_username: dict[str, User] = {u.sdut_username.lower(): u for u in user_rows}

        prob_rows = (
            await db.execute(select(Problem).where(Problem.platform == Platform.SDUT.value))
        ).scalars().all()
        prob_by_key: dict[str, Problem] = {p.remote_problem_key: p for p in prob_rows}

        run_ids = [item.run_id for item in results]
        existing_subs = (
            await db.execute(
                select(Submission).where(
                    Submission.platform == Platform.SDUT.value,
                    Submission.remote_run_id.in_(run_ids),
                )
            )
        ).scalars().all()
        subs_by_user_run: dict[tuple[int, str], Submission] = {
            (s.user_id, s.remote_run_id): s for s in existing_subs
        }

        for item in results:
            if item.problem is None:
                continue
            raw_user = (item.raw_payload or {}).get("user")
            raw_user_dict = raw_user if isinstance(raw_user, dict) else {}
            raw_uname = str(raw_user_dict.get("username") or item.handle or "").strip()
            if not raw_uname:
                continue
            raw_uid_val = raw_user_dict.get("userId")
            sdut_uid = int(raw_uid_val) if raw_uid_val is not None else None

            user = (
                user_by_sdut_id.get(sdut_uid)
                if sdut_uid is not None
                else None
            ) or user_by_username.get(raw_uname.lower())

            if user is None:
                nickname = str(raw_user_dict.get("nickname") or raw_uname).strip()[:128]
                avatar_url = resolve_sdut_avatar_url(raw_user_dict.get("avatar"))
                user = User(
                    sdut_username=raw_uname[:64],
                    sdut_user_id=sdut_uid,
                    nickname=nickname,
                    avatar_url=avatar_url,
                    status="active",
                    is_superadmin=raw_uname.lower() in settings.superadmin_username_set,
                    created_at=now,
                    updated_at=now,
                )
                db.add(user)
                await db.flush()
                if sdut_uid is not None:
                    user_by_sdut_id[sdut_uid] = user
                user_by_username[raw_uname.lower()] = user
                created_users += 1
            elif sdut_uid is not None and user.sdut_user_id is None:
                user.sdut_user_id = sdut_uid
                user_by_sdut_id[sdut_uid] = user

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
                created_problems += 1

            sub_key = (user.id, item.run_id)
            existing = subs_by_user_run.get(sub_key)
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
                    user_id=user.id,
                    problem_id=prob.id,
                    platform=Platform.SDUT.value,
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
                subs_by_user_run[sub_key] = new_sub

            synced_count += 1
            touched_pairs.add((user.id, prob.id))

        if touched_pairs:
            await db.flush()
            for uid, pid in touched_pairs:
                await recompute_user_problem_progress(db, user_id=uid, problem_id=pid)

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        summary = (
            f"{mode_label}同步完成：拉取 {len(results)} 条，入库/更新 {synced_count} 条"
            f"（新用户 {created_users}，新题目 {created_problems}，游标 -> {max_seen_id}）"
        )
        add_scrape_log(
            db,
            category="sdut_global_sync",
            platform=Platform.SDUT.value,
            target=f"cursor:{last_sol_id or 0}->{max_seen_id}",
            status="success",
            duration_ms=elapsed_ms,
            summary=summary,
            detail={
                "mode": mode_label,
                "fetched": len(results),
                "synced": synced_count,
                "created_users": created_users,
                "created_problems": created_problems,
                "last_solution_id": max_seen_id,
            },
        )
        await db.commit()

    new_cursor = {"last_solution_id": max_seen_id} if max_seen_id > 0 else cursor_json
    return summary, None, new_cursor


JobHandler = Callable[..., Awaitable[tuple[str, str | None, dict[str, Any] | None]]]

_JOB_HANDLERS: dict[str, JobHandler] = {
    JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC: run_sdut_global_submissions_sync,
}


async def _claim_job(
    db: AsyncSession, job_key: str, now: datetime
) -> tuple[bool, dict[str, Any] | None]:
    """Atomically acquire a DB lease for job_key so multiple workers never run it concurrently."""
    lease_until = now + timedelta(seconds=_JOB_LEASE_SECONDS)
    stmt = (
        update(ScheduledJob)
        .where(
            ScheduledJob.job_key == job_key,
            or_(
                ScheduledJob.locked_until.is_(None),
                ScheduledJob.locked_until < now,
            ),
        )
        .values(
            status="running",
            locked_until=lease_until,
            updated_at=now,
        )
    )
    res = await db.execute(stmt)
    await db.commit()
    if (res.rowcount or 0) == 0:
        return False, None
    job = (
        await db.execute(select(ScheduledJob).where(ScheduledJob.job_key == job_key))
    ).scalar_one_or_none()
    return True, (dict(job.cursor_json) if job and isinstance(job.cursor_json, dict) else None)


async def run_due_jobs_once(
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
) -> list[str]:
    """Check for due or manually requested jobs, claim and execute them once."""
    async with session_factory() as db:
        jobs = await ensure_default_jobs(db)
        now = utcnow()
        candidate_keys: list[str] = []
        for job in jobs:
            locked_until = _as_utc(job.locked_until)
            next_run_at = _as_utc(job.next_run_at)
            is_unlocked = locked_until is None or locked_until < now
            if not is_unlocked:
                continue
            is_requested = job.run_requested_at is not None
            is_due = job.enabled and (next_run_at is None or next_run_at <= now)
            if is_requested or is_due:
                candidate_keys.append(job.job_key)

    executed: list[str] = []
    for job_key in candidate_keys:
        handler = _JOB_HANDLERS.get(job_key)
        if handler is None:
            continue

        now = utcnow()
        async with session_factory() as db:
            claimed, cursor_json = await _claim_job(db, job_key, now)
        if not claimed:
            continue

        executed.append(job_key)
        t0 = time.monotonic()
        last_status = "success"
        summary = ""
        error_text: str | None = None
        new_cursor = cursor_json
        try:
            summary, error_text, new_cursor = await handler(
                session_factory=session_factory,
                adapter_factory=adapter_factory,
                cursor_json=cursor_json,
            )
            if error_text:
                last_status = "failed"
        except Exception as exc:
            last_status = "failed"
            summary = f"任务执行异常：{exc}"[:512]
            error_text = str(exc)[:2000]
            log.opt(exception=True).error("scheduled job {} crashed", job_key)

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        finished_at = utcnow()
        async with session_factory() as db:
            job = (
                await db.execute(select(ScheduledJob).where(ScheduledJob.job_key == job_key))
            ).scalar_one_or_none()
            if job is not None:
                job.status = "idle"
                job.last_run_at = finished_at
                job.last_status = last_status
                job.last_duration_ms = elapsed_ms
                job.last_summary = summary[:512]
                job.last_error = error_text[:2000] if error_text else None
                job.cursor_json = new_cursor
                job.next_run_at = finished_at + timedelta(seconds=job.interval_seconds)
                job.run_requested_at = None
                job.locked_until = None
                job.updated_at = finished_at
                await db.commit()

        log.info(
            "scheduled job {} finished -> {} in {}ms: {}",
            job_key,
            last_status,
            elapsed_ms,
            summary,
        )

    return executed


async def worker_loop(
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    poll_seconds: float = 5.0,
) -> None:
    """Long-running scheduler loop that polls PostgreSQL for due/requested jobs."""
    log.info("crawler worker loop started (poll={}s)", poll_seconds)
    async with session_factory() as db:
        await ensure_default_jobs(db)

    while True:
        try:
            await run_due_jobs_once(
                session_factory=session_factory,
                adapter_factory=adapter_factory,
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            log.opt(exception=True).error("crawler worker tick failed")
        await asyncio.sleep(poll_seconds)
