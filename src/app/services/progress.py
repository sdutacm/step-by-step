from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import Submission, UserProblemProgress
from remote.models import Verdict


async def recompute_user_problem_progress(
    db: AsyncSession,
    *,
    user_id: int,
    problem_id: int,
) -> UserProblemProgress | None:
    """Recompute materialized user_problem_progress row from submissions table."""
    subs = (
        await db.execute(
            select(Submission)
            .where(Submission.user_id == user_id, Submission.problem_id == problem_id)
            .order_by(Submission.submitted_at.asc(), Submission.id.asc())
        )
    ).scalars().all()

    existing = (
        await db.execute(
            select(UserProblemProgress).where(
                UserProblemProgress.user_id == user_id,
                UserProblemProgress.problem_id == problem_id,
            )
        )
    ).scalar_one_or_none()

    if not subs:
        if existing is not None:
            await db.delete(existing)
        return None

    first_ac: Submission | None = next((s for s in subs if s.verdict == Verdict.AC.value), None)
    latest = subs[-1]
    attempt_count = len(subs)
    now = utcnow()

    if existing is None:
        progress = UserProblemProgress(
            user_id=user_id,
            problem_id=problem_id,
            is_solved=first_ac is not None,
            first_ac_at=first_ac.submitted_at if first_ac else None,
            first_ac_submission_id=first_ac.id if first_ac else None,
            attempt_count=attempt_count,
            last_verdict=latest.verdict,
            last_submitted_at=latest.submitted_at,
            updated_at=now,
        )
        db.add(progress)
        return progress

    existing.is_solved = first_ac is not None
    existing.first_ac_at = first_ac.submitted_at if first_ac else None
    existing.first_ac_submission_id = first_ac.id if first_ac else None
    existing.attempt_count = attempt_count
    existing.last_verdict = latest.verdict
    existing.last_submitted_at = latest.submitted_at
    existing.updated_at = now
    return existing


async def upsert_submission_and_progress(
    db: AsyncSession,
    *,
    user_id: int,
    problem_id: int,
    platform: str,
    remote_run_id: str,
    source: str,
    verdict: str,
    raw_verdict: str = "",
    language: str | None = None,
    language_id: str | None = None,
    time_ms: int | None = None,
    memory_kb: int | None = None,
    code: str | None = None,
    compile_info: str | None = None,
    remote_url: str | None = None,
    submitted_at: datetime | None = None,
) -> Submission:
    """Idempotently upsert a submission and refresh user_problem_progress."""
    now = utcnow()
    sub_time = submitted_at or now
    existing = (
        await db.execute(
            select(Submission).where(
                Submission.user_id == user_id,
                Submission.platform == platform,
                Submission.remote_run_id == remote_run_id,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        sub = Submission(
            user_id=user_id,
            problem_id=problem_id,
            platform=platform,
            remote_run_id=remote_run_id,
            source=source,
            verdict=verdict,
            raw_verdict=raw_verdict,
            language=language,
            language_id=language_id,
            time_ms=time_ms,
            memory_kb=memory_kb,
            code=code,
            compile_info=compile_info,
            remote_url=remote_url,
            submitted_at=sub_time,
            created_at=now,
            updated_at=now,
        )
        db.add(sub)
        await db.flush()
    else:
        sub = existing
        sub.verdict = verdict
        if raw_verdict:
            sub.raw_verdict = raw_verdict
        if language is not None:
            sub.language = language
        if time_ms is not None:
            sub.time_ms = time_ms
        if memory_kb is not None:
            sub.memory_kb = memory_kb
        if compile_info is not None:
            sub.compile_info = compile_info
        if remote_url is not None:
            sub.remote_url = remote_url
        if submitted_at is not None:
            sub.submitted_at = submitted_at
        sub.updated_at = now
        await db.flush()

    await recompute_user_problem_progress(db, user_id=user_id, problem_id=problem_id)
    return sub


async def count_submissions(db: AsyncSession, user_id: int, problem_id: int) -> int:
    return (
        await db.execute(
            select(func.count(Submission.id)).where(
                Submission.user_id == user_id,
                Submission.problem_id == problem_id,
            )
        )
    ).scalar_one()
