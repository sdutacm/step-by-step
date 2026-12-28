from __future__ import annotations

import json

import httpx
import httpx2
import pytest
from conftest import make_mock_sdut_transport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.core.security import get_credential_cipher
from app.db.base import utcnow
from app.db.models import Problem, ScheduledJob, ScrapeLog, Submission, User, UserProblemProgress
from app.db.pg_session_store import DatabaseSessionStore
from app.services.scheduler import (
    JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC,
    clear_crawler_session_cache,
    ensure_default_jobs,
    run_due_jobs_once,
)
from remote.base import BaseAdapter
from remote.models import Platform
from remote.platforms.sdut import SDUTAdapter


async def _login(client: httpx.AsyncClient, username: str, password: str) -> None:
    resp = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200


async def test_admin_scheduled_jobs_api_rbac_update_and_trigger(
    api_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")

    # Regular user is forbidden
    await _login(api_client, "alice", "secret")
    assert (await api_client.get("/api/v1/admin/jobs")).status_code == 403

    # Superadmin sees the single SDUTOJ global sync job
    await _login(api_client, "rootadmin", "admin-password")
    res = await api_client.get("/api/v1/admin/jobs")
    assert res.status_code == 200
    jobs = res.json()
    assert [j["job_key"] for j in jobs] == [JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC]
    assert jobs[0]["interval_seconds"] == 60

    # Patch interval & enabled
    patched = await api_client.patch(
        f"/api/v1/admin/jobs/{JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC}",
        json={"enabled": False, "interval_seconds": 120},
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    assert patched.json()["interval_seconds"] == 120

    # Trigger manual run
    triggered = await api_client.post(
        f"/api/v1/admin/jobs/{JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC}/trigger"
    )
    assert triggered.status_code == 200
    assert triggered.json()["run_requested_at"] is not None


async def test_sdut_global_crawler_creates_shadow_users_and_advances_cursor(
    db_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_crawler_session_cache()
    monkeypatch.setattr(settings, "sdut_crawler_username", "bot")
    monkeypatch.setattr(settings, "sdut_crawler_password", "botpass")
    monkeypatch.setattr(settings, "sdut_crawler_initial_limit", 100)

    feed_rows = [
        {
            "solutionId": 5002,
            "result": 1,  # AC
            "time": 15,
            "memory": 1024,
            "language": "C++",
            "createdAt": "2026-12-28T10:05:00Z",
            "problem": {"problemId": 1000, "title": "A+B Problem"},
            "user": {"userId": 9001, "username": "shadow_stu", "nickname": "Shadow"},
        },
        {
            "solutionId": 5001,
            "result": 4,  # WA
            "time": 20,
            "memory": 1024,
            "language": "C++",
            "createdAt": "2026-12-28T10:00:00Z",
            "problem": {"problemId": 1000, "title": "A+B Problem"},
            "user": {"userId": 9001, "username": "shadow_stu", "nickname": "Shadow"},
        },
    ]

    base_transport = make_mock_sdut_transport(
        {"bot": {"password": "botpass", "userId": 1, "nickname": "Bot", "avatar": None}}
    )
    list_calls: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/api/getSolutionList"):
            body = json.loads(request.content.decode())
            list_calls.append(body)
            # Ensure global pull does NOT pass userId or username
            assert "userId" not in body
            assert "username" not in body
            return httpx2.Response(200, json={"success": True, "data": {"rows": feed_rows}})
        return base_transport.handle_request(request)

    transport = httpx2.MockTransport(handler)

    def adapter_factory(
        platform: Platform, sf: async_sessionmaker[AsyncSession]
    ) -> BaseAdapter:
        store = DatabaseSessionStore(sf)
        cipher = get_credential_cipher()
        if platform == Platform.SDUT:
            return SDUTAdapter(store=store, cipher=cipher, transport=transport)
        raise AssertionError(f"Unexpected platform: {platform}")

    async with db_session_factory() as db:
        await ensure_default_jobs(db)
        job = (
            await db.execute(
                select(ScheduledJob).where(
                    ScheduledJob.job_key == JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC
                )
            )
        ).scalar_one()
        job.run_requested_at = utcnow()
        await db.commit()

    executed = await run_due_jobs_once(
        session_factory=db_session_factory,
        adapter_factory=adapter_factory,
    )
    assert executed == [JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC]
    assert len(list_calls) == 1

    async with db_session_factory() as db:
        # Shadow user was auto-created
        shadow = (
            await db.execute(select(User).where(User.sdut_username == "shadow_stu"))
        ).scalar_one()
        assert shadow.sdut_user_id == 9001
        assert shadow.nickname == "Shadow"

        # Problem was auto-created as pending
        prob = (
            await db.execute(
                select(Problem).where(
                    Problem.platform == "sdut",
                    Problem.remote_problem_key == "1000",
                )
            )
        ).scalar_one()
        assert prob.statement_status == "pending"

        # Submissions and progress were stored
        subs = (await db.execute(select(Submission))).scalars().all()
        assert len(subs) == 2
        prog = (
            await db.execute(
                select(UserProblemProgress).where(
                    UserProblemProgress.user_id == shadow.id,
                    UserProblemProgress.problem_id == prob.id,
                )
            )
        ).scalar_one()
        assert prog.is_solved is True
        assert prog.attempt_count == 2

        # Cursor advanced to 5002 & scrape log recorded
        job = (
            await db.execute(
                select(ScheduledJob).where(
                    ScheduledJob.job_key == JOB_SDUT_GLOBAL_SUBMISSIONS_SYNC
                )
            )
        ).scalar_one()
        assert job.cursor_json == {"last_solution_id": 5002}
        assert job.last_status == "success"
        logs = (await db.execute(select(ScrapeLog))).scalars().all()
        assert len(logs) == 1
        assert logs[0].category == "sdut_global_sync"
