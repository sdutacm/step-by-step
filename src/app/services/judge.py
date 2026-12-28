from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.core.logging import log
from app.db.base import utcnow
from app.db.models import Problem, RemoteSession, Submission
from app.db.session import async_session_factory
from app.services.progress import upsert_submission_and_progress
from app.services.remote_factory import AdapterFactory, default_adapter_factory, problem_to_ref
from app.services.scrape_log import add_scrape_log
from remote.exceptions import RemoteError, SessionExpiredError, UnsupportedOperationError
from remote.models import Capability, Platform, SubmissionRequest, SubmissionResult, Verdict


class SubmissionEventBus:
    """In-memory pub/sub for streaming real-time SSE judge status updates."""

    def __init__(self) -> None:
        self._subscribers: dict[int, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, submission_id: int) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[submission_id].add(queue)
        return queue

    def unsubscribe(self, submission_id: int, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(submission_id)
        if subs is not None:
            subs.discard(queue)
            if not subs:
                self._subscribers.pop(submission_id, None)

    def publish(self, submission_id: int, event_name: str, data: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(submission_id, ())):
            queue.put_nowait({"event": event_name, "data": data})


event_bus = SubmissionEventBus()
_ACTIVE_POLL_TASKS: dict[int, asyncio.Task[None]] = {}


def format_sse(event_name: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event_name}\ndata: {payload}\n\n"


def _status_payload(sub: Submission) -> dict[str, Any]:
    return {
        "submission_id": sub.id,
        "verdict": sub.verdict,
        "raw_verdict": sub.raw_verdict,
        "time_ms": sub.time_ms,
        "memory_kb": sub.memory_kb,
        "language": sub.language,
        "compile_info": sub.compile_info,
        "remote_url": sub.remote_url,
        "is_final": (
            Verdict(sub.verdict).is_final
            if sub.verdict in Verdict._value2member_map_
            else True
        ),
    }


async def _poll_submission_task(
    submission_id: int,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    adapter_factory: AdapterFactory,
    initial_interval: float = 1.5,
    timeout: float = 120.0,
) -> None:
    try:
        async with session_factory() as db:
            sub = (
                await db.execute(select(Submission).where(Submission.id == submission_id))
            ).scalar_one_or_none()
            if sub is None:
                return
            problem = (
                await db.execute(select(Problem).where(Problem.id == sub.problem_id))
            ).scalar_one_or_none()
            if problem is None:
                return
            user_id = sub.user_id
            platform = Platform(sub.platform)
            remote_run_id = sub.remote_run_id
            problem_ref = problem_to_ref(problem.platform, problem.remote_problem_key)

        adapter = adapter_factory(platform, session_factory)

        async def on_update(result: SubmissionResult) -> None:
            async with session_factory() as db:
                updated = await upsert_submission_and_progress(
                    db,
                    user_id=user_id,
                    problem_id=problem.id,
                    platform=platform.value,
                    remote_run_id=remote_run_id,
                    source="site",
                    verdict=result.verdict.value,
                    raw_verdict=result.raw_verdict,
                    language=result.language,
                    time_ms=result.time_ms,
                    memory_kb=result.memory_kb,
                    compile_info=result.compile_info,
                    remote_url=result.url,
                    submitted_at=result.submitted_at,
                )
                await db.commit()
                event_bus.publish(submission_id, "status", _status_payload(updated))

        async with adapter:
            result = await adapter.wait_for_verdict(
                str(user_id),
                remote_run_id,
                problem=problem_ref,
                initial_interval=initial_interval,
                timeout=timeout,
                on_update=on_update,
            )

        log.info(
            "verdict final: submission={} platform={} run_id={} verdict={}",
            submission_id,
            platform.value,
            remote_run_id,
            result.verdict.value,
        )
        event_bus.publish(submission_id, "done", {"submission_id": submission_id})
    except TimeoutError:
        log.warning(
            "verdict polling timed out: submission={} platform={} run_id={}",
            submission_id,
            platform.value,
            remote_run_id,
        )
        event_bus.publish(
            submission_id,
            "done",
            {"submission_id": submission_id, "timed_out": True},
        )
    except Exception as exc:
        log.opt(exception=True).warning(
            "verdict polling failed: submission={} platform={} run_id={}",
            submission_id,
            platform.value,
            remote_run_id,
        )
        event_bus.publish(
            submission_id,
            "done",
            {"submission_id": submission_id, "error": str(exc)},
        )
    finally:
        _ACTIVE_POLL_TASKS.pop(submission_id, None)


def schedule_verdict_polling(
    submission_id: int,
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    initial_interval: float = 1.5,
) -> asyncio.Task[None]:
    existing = _ACTIVE_POLL_TASKS.get(submission_id)
    if existing is not None and not existing.done():
        return existing
    task = asyncio.create_task(
        _poll_submission_task(
            submission_id,
            session_factory=session_factory,
            adapter_factory=adapter_factory,
            initial_interval=initial_interval,
        )
    )
    _ACTIVE_POLL_TASKS[submission_id] = task
    return task


async def submit_code(
    db: AsyncSession,
    *,
    user_id: int,
    problem: Problem,
    language_id: str,
    code: str,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
    poll_initial_interval: float = 1.5,
) -> Submission:
    platform = Platform(problem.platform)

    # Check user has a bound session for this platform
    bound = (
        await db.execute(
            select(RemoteSession).where(
                RemoteSession.user_id == user_id,
                RemoteSession.platform == platform.value,
            )
        )
    ).scalar_one_or_none()
    if bound is None:
        raise AppError(
            400,
            "REMOTE_ACCOUNT_NOT_BOUND",
            f"请先在账号绑定页面绑定 {problem.source_label} 账号后再提交",
        )

    adapter = adapter_factory(platform, session_factory)
    if Capability.DIRECT_SUBMIT not in adapter.capabilities:
        raise AppError(
            400,
            "DIRECT_SUBMIT_UNSUPPORTED",
            f"{problem.source_label} 暂不支持站内直接提交，请前往原 OJ 提交后同步记录",
        )

    problem_ref = problem_to_ref(problem.platform, problem.remote_problem_key)
    req = SubmissionRequest(problem=problem_ref, language_id=language_id, code=code)
    t0 = time.monotonic()
    target = f"{problem.platform}:{problem.remote_problem_key}"

    try:
        async with adapter:
            receipt = await adapter.submit(str(user_id), req)
    except SessionExpiredError as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        bound.is_valid = False
        add_scrape_log(
            db,
            category="remote_submit",
            platform=platform.value,
            target=target,
            status="failed",
            duration_ms=elapsed_ms,
            summary="远程提交失败：会话已过期",
            error=str(exc),
            user_id=user_id,
        )
        await db.commit()
        raise AppError(
            401,
            "REMOTE_SESSION_EXPIRED",
            f"{problem.source_label} 登录会话已过期，请重新绑定后再提交",
        ) from exc
    except UnsupportedOperationError as exc:
        raise AppError(400, "DIRECT_SUBMIT_UNSUPPORTED", str(exc)) from exc
    except RemoteError as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        add_scrape_log(
            db,
            category="remote_submit",
            platform=platform.value,
            target=target,
            status="failed",
            duration_ms=elapsed_ms,
            summary=f"向 {problem.source_label} 提交失败",
            error=str(exc),
            user_id=user_id,
        )
        await db.commit()
        raise AppError(
            502,
            "REMOTE_SUBMIT_FAILED",
            f"向 {problem.source_label} 提交失败：{exc}",
        ) from exc

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    sub = await upsert_submission_and_progress(
        db,
        user_id=user_id,
        problem_id=problem.id,
        platform=platform.value,
        remote_run_id=receipt.run_id,
        source="site",
        verdict=Verdict.PENDING.value,
        raw_verdict="Pending",
        language=language_id,
        language_id=language_id,
        code=code,
        remote_url=receipt.url,
        submitted_at=receipt.submitted_at,
    )
    add_scrape_log(
        db,
        category="remote_submit",
        platform=platform.value,
        target=target,
        status="success",
        duration_ms=elapsed_ms,
        summary=f"站内提交成功：run_id={receipt.run_id} ({language_id})",
        detail={"submission_id": sub.id, "run_id": receipt.run_id, "language_id": language_id},
        user_id=user_id,
    )
    await db.commit()
    await db.refresh(sub)

    schedule_verdict_polling(
        sub.id,
        session_factory=session_factory,
        adapter_factory=adapter_factory,
        initial_interval=poll_initial_interval,
    )
    return sub


async def recover_pending_submissions(
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
) -> int:
    """Resume polling for recent PENDING/JUDGING submissions after server restart."""
    cutoff = utcnow() - timedelta(minutes=10)
    async with session_factory() as db:
        pending_ids = (
            await db.execute(
                select(Submission.id).where(
                    Submission.verdict.in_([Verdict.PENDING.value, Verdict.JUDGING.value]),
                    Submission.created_at >= cutoff,
                )
            )
        ).scalars().all()
    for sub_id in pending_ids:
        schedule_verdict_polling(
            sub_id,
            session_factory=session_factory,
            adapter_factory=adapter_factory,
        )
    log.info("recovered {} pending submission(s) for verdict polling", len(pending_ids))
    return len(pending_ids)
