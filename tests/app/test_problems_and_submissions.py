from __future__ import annotations

import asyncio
import json

import httpx
import httpx2
import pytest
from conftest import make_mock_sdut_transport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.routers.auth import get_sdut_adapter_factory
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.db.models import Organization, OrgMembership, Problem, UserProblemProgress
from app.main import create_app
from app.services.problem_languages import clear_languages_cache
from remote.base import BaseAdapter
from remote.crypto import CredentialCipher
from remote.models import Platform
from remote.platforms.sdut import SDUTAdapter
from remote.store import SessionStore


def make_full_sdut_mock_transport(
    valid_users: dict[str, dict[str, object]],
    counters: dict[str, int] | None = None,
) -> httpx2.MockTransport:
    poll_count = {"n": 0}
    base_transport = make_mock_sdut_transport(valid_users)

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/api/getProblemDetail"):
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "problemId": 1000,
                        "title": "A+B Problem",
                        "timeLimit": 1000,
                        "memoryLimit": 65536,
                        "description": "<p>Compute a+b</p><script>alert(1)</script>",
                        "input": "<p>Two ints</p>",
                        "output": "<p>Sum</p>",
                        "samples": [{"in": "1 2", "out": "3"}],
                        "hint": "<p>Easy</p>",
                    },
                },
            )
        if path.endswith("/api/getLanguageConfig"):
            if counters is not None:
                counters["getLanguageConfig"] = counters.get("getLanguageConfig", 0) + 1
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": [
                        {"language": "C++", "version": "g++ 12"},
                        {"language": "Python3", "version": "3.12"},
                    ],
                },
            )
        if path.endswith("/api/submitSolution"):
            return httpx2.Response(
                200,
                json={"success": True, "data": {"solutionId": 99001}},
            )
        if path.endswith("/api/getSolutionDetail"):
            poll_count["n"] += 1
            result_code = 12 if poll_count["n"] == 1 else 1  # Judging -> AC
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "solutionId": 99001,
                        "problemId": 1000,
                        "result": result_code,
                        "time": 12,
                        "memory": 2048,
                        "language": "C++",
                        "user": {"username": "alice"},
                    },
                },
            )
        return base_transport.handle_request(request)

    return httpx2.MockTransport(handler)


@pytest.fixture
async def full_api_client(
    db_session_factory: async_sessionmaker[AsyncSession],
    mock_sdut_users: dict[str, dict[str, object]],
) -> httpx.AsyncClient:
    from app.db.session import get_db

    clear_languages_cache()
    users = dict(mock_sdut_users)
    users["bob"] = {"password": "bobpw", "userId": 1002, "nickname": "Bob", "avatar": None}
    counters: dict[str, int] = {}
    transport = make_full_sdut_mock_transport(users, counters=counters)
    app = create_app()
    app.state.mock_counters = counters

    async def override_get_db():
        async with db_session_factory() as session:
            yield session

    def override_sdut_factory(store: SessionStore, cipher: CredentialCipher) -> SDUTAdapter:
        return SDUTAdapter(store=store, cipher=cipher, transport=transport)

    def override_adapter_factory(
        platform: Platform, sf: async_sessionmaker[AsyncSession]
    ) -> BaseAdapter:
        from app.core.security import get_credential_cipher
        from app.db.pg_session_store import DatabaseSessionStore

        store = DatabaseSessionStore(sf)
        cipher = get_credential_cipher()
        if platform == Platform.SDUT:
            return SDUTAdapter(store=store, cipher=cipher, transport=transport)
        raise AssertionError(f"Unexpected platform {platform}")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_sdut_adapter_factory] = lambda: override_sdut_factory
    app.dependency_overrides[get_adapter_factory] = lambda: override_adapter_factory
    app.dependency_overrides[get_session_factory] = lambda: db_session_factory

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client


async def test_problem_statement_fetch_sanitize_and_languages(
    full_api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    prob = Problem(
        platform="sdut",
        remote_problem_key="1000",
        source_label="SDUTOJ",
        title="A+B Problem",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1000",
    )
    db_session.add(prob)
    await db_session.commit()

    await full_api_client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
    )

    detail = await full_api_client.get("/api/v1/problems/SDUTOJ/1000")
    assert detail.status_code == 200
    body = detail.json()
    assert body["id"] == prob.id
    assert body["statement_status"] == "ready"
    assert body["time_limit_ms"] == 1000
    assert "<script>" not in body["statement"]["description_html"]
    assert "Compute a+b" in body["statement"]["description_html"]
    assert body["statement"]["samples"] == [{"input": "1 2", "output": "3"}]

    langs = await full_api_client.get("/api/v1/problems/SDUTOJ/1000/languages")
    assert langs.status_code == 200
    assert [lang["id"] for lang in langs.json()] == ["C++", "Python3"]

    # Another SDUT problem reuses the platform language cache without re-fetching remotely
    langs_cached = await full_api_client.get("/api/v1/problems/SDUTOJ/1152/languages")
    assert langs_cached.status_code == 200
    assert [lang["id"] for lang in langs_cached.json()] == ["C++", "Python3"]
    assert full_api_client._transport.app.state.mock_counters.get("getLanguageConfig") == 1

    # Opening an unseeded problem by source/remote_id auto-creates it in DB and fetches statement
    unseeded = await full_api_client.get("/api/v1/problems/SDUTOJ/1005")
    assert unseeded.status_code == 200
    bk_data = unseeded.json()
    assert bk_data["platform"] == "sdut"
    assert bk_data["remote_problem_key"] == "1005"
    assert bk_data["statement_status"] == "ready"
    assert bk_data["title"] == "A+B Problem"


async def test_submit_poll_sse_and_code_visibility_rbac(
    full_api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    prob = Problem(
        platform="sdut",
        remote_problem_key="1000",
        source_label="SDUTOJ",
        title="A+B Problem",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1000",
    )
    db_session.add(prob)
    await db_session.commit()

    # Alice logs in (auto-binds SDUT) and submits
    alice_res = await full_api_client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
    )
    alice_id = alice_res.json()["id"]

    # Check remote bindings list
    bindings = await full_api_client.get("/api/v1/remote/bindings")
    assert bindings.status_code == 200
    sdut_binding = next(b for b in bindings.json() if b["platform"] == "sdut")
    assert sdut_binding["is_bound"] is True

    sub_resp = await full_api_client.post(
        "/api/v1/submissions",
        json={"problem_id": prob.id, "language_id": "C++", "code": "int main(){return 0;}"},
    )
    assert sub_resp.status_code == 201
    sub_id = sub_resp.json()["id"]
    assert sub_resp.json()["verdict"] == "PENDING"

    # Wait briefly for background poller to reach AC (mock takes 2 polls)
    for _ in range(30):
        await asyncio.sleep(0.15)
        check = await full_api_client.get(f"/api/v1/submissions/{sub_id}")
        if check.json()["verdict"] == "AC":
            break
    assert check.json()["verdict"] == "AC"
    assert check.json()["code"] == "int main(){return 0;}"

    # SSE stream on finalized submission immediately returns status + done
    sse_resp = await full_api_client.get(f"/api/v1/submissions/{sub_id}/events")
    assert sse_resp.status_code == 200
    assert "event: status" in sse_resp.text
    assert "event: done" in sse_resp.text
    assert '"verdict": "AC"' in sse_resp.text

    # Verify materialized progress updated
    prog = (
        await db_session.execute(
            select(UserProblemProgress).where(
                UserProblemProgress.user_id == alice_id,
                UserProblemProgress.problem_id == prob.id,
            )
        )
    ).scalar_one()
    assert prog.is_solved is True
    assert prog.attempt_count == 1

    # Bob logs in and joins same org as member -> can see Alice's submission metadata, NOT code
    bob_res = await full_api_client.post(
        "/api/v1/auth/login", json={"username": "bob", "password": "bobpw"}
    )
    bob_id = bob_res.json()["id"]
    org = Organization(slug="shared-org", name="Shared Org")
    db_session.add(org)
    await db_session.flush()
    db_session.add_all(
        [
            OrgMembership(org_id=org.id, user_id=alice_id, role="member", status="active"),
            OrgMembership(org_id=org.id, user_id=bob_id, role="member", status="active"),
        ]
    )
    await db_session.commit()

    bob_list = await full_api_client.get(
        "/api/v1/submissions", params={"user_id": alice_id, "problem_id": prob.id}
    )
    assert bob_list.status_code == 200
    assert len(bob_list.json()) == 1
    assert bob_list.json()[0]["verdict"] == "AC"
    assert bob_list.json()[0]["code"] is None
    assert bob_list.json()[0]["can_view_code"] is False

    # Bob cannot fetch direct submission detail with code
    assert (await full_api_client.get(f"/api/v1/submissions/{sub_id}")).status_code == 403

    # Promote Bob to org_admin -> now Bob CAN view Alice's code
    bob_mem = (
        await db_session.execute(
            select(OrgMembership).where(
                OrgMembership.org_id == org.id, OrgMembership.user_id == bob_id
            )
        )
    ).scalar_one()
    bob_mem.role = "org_admin"
    await db_session.commit()

    admin_detail = await full_api_client.get(f"/api/v1/submissions/{sub_id}")
    assert admin_detail.status_code == 200
    assert admin_detail.json()["code"] == "int main(){return 0;}"
    assert json.loads(
        sse_resp.text.split("data: ")[1].split("\n")[0]
    )["verdict"] == "AC"

    # Test /submissions/feed: cursor pagination, org feed sees Alice, only_mine filters to Bob (0)
    feed_all = await full_api_client.get(
        "/api/v1/submissions/feed", params={"org_id": org.id, "only_mine": "false", "page_size": 1}
    )
    assert feed_all.status_code == 200
    feed_all_body = feed_all.json()
    assert len(feed_all_body["items"]) == 1
    assert feed_all_body["has_more"] is False
    assert feed_all_body["next_cursor"] is None
    assert feed_all_body["items"][0]["can_view_code"] is True  # Bob is now org_admin

    feed_mine = await full_api_client.get(
        "/api/v1/submissions/feed", params={"org_id": org.id, "only_mine": "true"}
    )
    assert feed_mine.status_code == 200
    assert feed_mine.json()["items"] == []
    assert feed_mine.json()["has_more"] is False

    bad_cursor = await full_api_client.get(
        "/api/v1/submissions/feed", params={"org_id": org.id, "cursor": "not-a-valid-cursor"}
    )
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["error"]["code"] == "INVALID_CURSOR"


async def test_submissions_feed_cursor_pagination_across_pages(
    full_api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    from datetime import timedelta

    from app.db.base import utcnow
    from app.db.models import Submission

    alice = (
        await full_api_client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
        )
    ).json()
    prob = Problem(
        platform="sdut",
        remote_problem_key="2000",
        source_label="SDUTOJ",
        title="Cursor Test",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/2000",
    )
    db_session.add(prob)
    await db_session.flush()

    base_ts = utcnow()
    for i in range(5):
        db_session.add(
            Submission(
                user_id=alice["id"],
                problem_id=prob.id,
                platform="sdut",
                remote_run_id=f"run-{i}",
                source="remote_sync",
                verdict="AC",
                submitted_at=base_ts - timedelta(seconds=i * 10),
            )
        )
    await db_session.commit()

    seen_runs: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        params: dict[str, object] = {"only_mine": "true", "page_size": 2}
        if cursor:
            params["cursor"] = cursor
        resp = await full_api_client.get("/api/v1/submissions/feed", params=params)
        assert resp.status_code == 200
        body = resp.json()
        pages += 1
        seen_runs.extend(item["remote_run_id"] for item in body["items"])
        if not body["has_more"]:
            assert body["next_cursor"] is None
            break
        cursor = body["next_cursor"]
        assert cursor is not None

    assert pages == 3
    assert seen_runs == ["run-0", "run-1", "run-2", "run-3", "run-4"]
