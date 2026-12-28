from __future__ import annotations

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routers.stats import clear_stats_cache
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


async def test_public_stats_overview_without_auth(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    clear_stats_cache()
    now = utcnow()

    user = User(sdut_username="alice", nickname="Alice", status="active")
    org = Organization(slug="acm-stats", name="ACM Stats", is_active=True)
    prob = Problem(
        platform="sdut",
        remote_problem_key="1000",
        source_label="SDUTOJ",
        title="A+B",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1000",
    )
    plist = ProblemList(org_id=None, title="Step 1", is_builtin=True)
    db_session.add_all([user, org, prob, plist])
    await db_session.flush()

    plan = Plan(org_id=org.id, title="Week 1", created_by=user.id)
    sub_ac = Submission(
        user_id=user.id,
        problem_id=prob.id,
        platform="sdut",
        remote_run_id="r-1",
        source="direct",
        verdict="AC",
        time_ms=120,
        memory_kb=2048,
        submitted_at=now,
    )
    sub_wa = Submission(
        user_id=user.id,
        problem_id=prob.id,
        platform="sdut",
        remote_run_id="r-2",
        source="direct",
        verdict="WA",
        time_ms=30,
        memory_kb=None,
        submitted_at=now,
    )
    progress = UserProblemProgress(
        user_id=user.id,
        problem_id=prob.id,
        is_solved=True,
        attempt_count=2,
        last_verdict="AC",
        last_submitted_at=now,
    )
    db_session.add_all([plan, sub_ac, sub_wa, progress])
    await db_session.commit()

    # Accessible without logging in
    resp = await api_client.get("/api/v1/stats/overview")
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_users"] == 1
    assert data["total_organizations"] == 1
    assert data["total_problems"] == 1
    assert data["total_problem_lists"] == 1
    assert data["total_plans"] == 1
    assert data["total_submissions"] == 2
    assert data["total_ac_submissions"] == 1
    assert data["total_time_ms"] == 150
    assert data["total_memory_kb"] == 2048
    assert data["total_solved_pairs"] == 1
    assert data["active_users_7d"] == 1
    assert data["submissions_7d"] == 2
    assert data["submissions_30d"] == 2
    assert len(data["daily_submissions"]) == 30
    assert sum(p["total"] for p in data["daily_submissions"]) == 2
    assert sum(p["ac"] for p in data["daily_submissions"]) == 1
    assert data["platforms"] == [
        {"platform": "sdut", "problem_count": 1, "submission_count": 2, "ac_count": 1}
    ]
    assert {v["verdict"]: v["count"] for v in data["verdicts"]} == {"AC": 1, "WA": 1}
