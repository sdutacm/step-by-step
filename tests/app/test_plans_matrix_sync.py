from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import httpx2
import pytest
from conftest import make_mock_sdut_transport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.routers.auth import get_sdut_adapter_factory
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.config import settings
from app.core.security import get_credential_cipher
from app.db.models import Organization, OrgMembership, Problem, ProblemList, ProblemListItem
from app.db.pg_session_store import DatabaseSessionStore
from app.db.session import get_db
from app.main import create_app
from app.services.progress import upsert_submission_and_progress
from remote.base import BaseAdapter
from remote.crypto import CredentialCipher
from remote.models import Platform, SessionKey, SessionState
from remote.platforms.openjudge import OpenJudgeAdapter
from remote.platforms.sdut import SDUTAdapter
from remote.store import SessionStore


def make_sync_sdut_transport(
    valid_users: dict[str, dict[str, object]],
) -> httpx2.MockTransport:
    base = make_mock_sdut_transport(valid_users)

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/api/getSolutionList"):
            import json

            body = json.loads(request.content.decode("utf-8"))
            if body.get("userId") == 1001:
                return httpx2.Response(
                    200,
                    json={
                        "success": True,
                        "data": {
                            "rows": [
                                {
                                    "solutionId": 50001,
                                    "problemId": 1000,
                                    "result": 1,
                                    "time": 10,
                                    "memory": 1024,
                                    "language": "C++",
                                    "createdAt": "2026-03-02T10:00:00Z",
                                    "user": {"username": "alice"},
                                }
                            ]
                        },
                    },
                )
            return httpx2.Response(200, json={"success": True, "data": {"rows": []}})
        return base.handle_request(request)

    return httpx2.MockTransport(handler)


@pytest.fixture
async def plan_api_client(
    db_session_factory: async_sessionmaker[AsyncSession],
    mock_sdut_users: dict[str, dict[str, object]],
) -> httpx.AsyncClient:
    users = dict(mock_sdut_users)
    users["bob"] = {"password": "bobpw", "userId": 1002, "nickname": "Bob", "avatar": None}
    transport = make_sync_sdut_transport(users)
    app = create_app()

    async def override_get_db():
        async with db_session_factory() as session:
            yield session

    def override_sdut_factory(store: SessionStore, cipher: CredentialCipher) -> SDUTAdapter:
        return SDUTAdapter(store=store, cipher=cipher, transport=transport)

    def override_adapter_factory(
        platform: Platform, sf: async_sessionmaker[AsyncSession]
    ) -> BaseAdapter:
        store = DatabaseSessionStore(sf)
        cipher = get_credential_cipher()
        if platform == Platform.SDUT:
            return SDUTAdapter(store=store, cipher=cipher, transport=transport)
        if platform == Platform.OPENJUDGE:
            empty_html = "<html><table><tbody></tbody></table></html>"
            oj_transport = httpx2.MockTransport(lambda _req: httpx2.Response(200, text=empty_html))
            return OpenJudgeAdapter(store=store, cipher=cipher, transport=oj_transport)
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


async def test_plan_matrix_privacy_export_and_sync(
    plan_api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")

    # Log in users so accounts + SDUT sessions exist
    alice_id = (
        await plan_api_client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
        )
    ).json()["id"]
    bob_id = (
        await plan_api_client.post(
            "/api/v1/auth/login", json={"username": "bob", "password": "bobpw"}
        )
    ).json()["id"]
    await plan_api_client.post(
        "/api/v1/auth/login", json={"username": "rootadmin", "password": "admin-password"}
    )

    # Create org, memberships, problems, and a problem list
    org = Organization(slug="spring-2026", name="2026 春季班")
    p1 = Problem(
        platform="sdut",
        remote_problem_key="1000",
        source_label="SDUTOJ",
        title="A+B",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1000",
    )
    p2 = Problem(
        platform="sdut",
        remote_problem_key="1001",
        source_label="SDUTOJ",
        title="A-B",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1001",
    )
    plist = ProblemList(org_id=None, title="入门题单", is_builtin=True)
    db_session.add_all([org, p1, p2, plist])
    await db_session.flush()

    db_session.add_all(
        [
            OrgMembership(
                org_id=org.id,
                user_id=alice_id,
                role="member",
                status="active",
                display_name="爱丽丝",
                student_id="001",
            ),
            OrgMembership(
                org_id=org.id,
                user_id=bob_id,
                role="member",
                status="active",
                display_name="鲍勃",
                student_id="002",
            ),
            ProblemListItem(
                list_id=plist.id, problem_id=p1.id, specialty="基础", topic="顺序", position=0
            ),
            ProblemListItem(
                list_id=plist.id, problem_id=p2.id, specialty="基础", topic="分支", position=1
            ),
        ]
    )

    deadline = datetime(2026, 3, 10, 0, 0, tzinfo=UTC)
    # Bob: p1 AC late (after deadline), p2 attempted WA
    await upsert_submission_and_progress(
        db_session,
        user_id=bob_id,
        problem_id=p1.id,
        platform="sdut",
        remote_run_id="b-1",
        source="site",
        verdict="AC",
        submitted_at=deadline + timedelta(days=2),
    )
    await upsert_submission_and_progress(
        db_session,
        user_id=bob_id,
        problem_id=p2.id,
        platform="sdut",
        remote_run_id="b-2",
        source="site",
        verdict="WA",
        submitted_at=deadline - timedelta(days=1),
    )
    await db_session.commit()

    # Superadmin creates plan with hide_others_progress=True
    plan_resp = await plan_api_client.post(
        f"/api/v1/orgs/{org.id}/plans",
        json={
            "title": "第1阶段训练",
            "list_ids": [plist.id],
            "user_ids": [alice_id, bob_id],
            "end_at": deadline.isoformat(),
            "hide_others_progress": True,
        },
    )
    assert plan_resp.status_code == 201
    plan_id = plan_resp.json()["id"]

    # Trigger remote plan sync -> pulls Alice's AC on p1 (2026-03-02, before deadline!)
    sync_resp = await plan_api_client.post(f"/api/v1/plans/{plan_id}/sync")
    assert sync_resp.status_code == 200
    assert sync_resp.json()["synced_submissions"] >= 1

    # Admin sees BOTH Alice (ac_on_time) and Bob (ac_late + attempted)
    admin_matrix = (await plan_api_client.get(f"/api/v1/plans/{plan_id}/matrix")).json()
    assert len(admin_matrix["members"]) == 2
    assert admin_matrix["cells"][f"{alice_id}:{p1.id}"]["status"] == "ac_on_time"
    assert admin_matrix["cells"][f"{bob_id}:{p1.id}"]["status"] == "ac_late"
    assert admin_matrix["cells"][f"{bob_id}:{p2.id}"]["status"] == "attempted"
    assert admin_matrix["problems"][0]["solved_count"] == 2
    assert admin_matrix["problems"][0]["on_time_count"] == 1

    # Export CSV & XLSX (both normal and transposed)
    csv_resp = await plan_api_client.get(
        f"/api/v1/plans/{plan_id}/export", params={"format": "csv"}
    )
    assert csv_resp.status_code == 200
    assert "爱丽丝" in csv_resp.text and "补题" in csv_resp.text

    xlsx_resp = await plan_api_client.get(
        f"/api/v1/plans/{plan_id}/export",
        params={"format": "xlsx", "transpose": "true"},
    )
    assert xlsx_resp.status_code == 200
    assert len(xlsx_resp.content) > 100

    # Regular member (Bob) sees ONLY himself because hide_others_progress=True
    await plan_api_client.post(
        "/api/v1/auth/login", json={"username": "bob", "password": "bobpw"}
    )
    bob_matrix = (await plan_api_client.get(f"/api/v1/plans/{plan_id}/matrix")).json()
    assert len(bob_matrix["members"]) == 1
    assert bob_matrix["members"][0]["user_id"] == bob_id
    assert bob_matrix["plan"]["total_member_count"] == 2
    assert bob_matrix["problems"][0]["solved_count"] == 2


async def test_manual_sync_cooldown_is_per_platform(
    plan_api_client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    from app.services.sync import _LAST_USER_SYNC_MONO

    _LAST_USER_SYNC_MONO.clear()
    alice_id = (
        await plan_api_client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
        )
    ).json()["id"]

    # Pre-bind OpenJudge for Alice
    store = DatabaseSessionStore(db_session_factory)
    await store.save(
        SessionState(
            key=SessionKey(user_id=str(alice_id), platform=Platform.OPENJUDGE),
            auth_mode="cookie",
            handle="alice_oj",
            cookies={"PHPSESSID": "mock"},
        )
    )

    # First SDUT manual sync succeeds
    r1 = await plan_api_client.post("/api/v1/remote/bindings/sdut/sync")
    assert r1.status_code == 200

    # Immediate second SDUT sync hits per-platform 429 cooldown
    r2 = await plan_api_client.post("/api/v1/remote/bindings/sdut/sync")
    assert r2.status_code == 429
    assert r2.json()["error"]["code"] == "SYNC_COOLDOWN"
    assert r2.json()["error"]["detail"]["platform"] == "sdut"

    # Immediate OpenJudge sync succeeds independently (not blocked by SDUT cooldown)
    r3 = await plan_api_client.post("/api/v1/remote/bindings/openjudge/sync")
    assert r3.status_code == 200


async def test_plan_include_all_members_picks_up_future_joiners(
    plan_api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")

    alice_id = (
        await plan_api_client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "secret"}
        )
    ).json()["id"]
    bob_id = (
        await plan_api_client.post(
            "/api/v1/auth/login", json={"username": "bob", "password": "bobpw"}
        )
    ).json()["id"]
    await plan_api_client.post(
        "/api/v1/auth/login", json={"username": "rootadmin", "password": "admin-password"}
    )

    org = Organization(slug="dynamic-org", name="Dynamic Org")
    prob = Problem(
        platform="sdut",
        remote_problem_key="1000",
        source_label="SDUTOJ",
        title="A+B",
        source_url="https://oj.sdutacm.cn/onlinejudge3/problems/1000",
    )
    plist = ProblemList(org_id=None, title="Dynamic List", is_builtin=False)
    db_session.add_all([org, prob, plist])
    await db_session.flush()
    # Only Alice is in the org when the plan is created
    db_session.add_all(
        [
            OrgMembership(
                org_id=org.id,
                user_id=alice_id,
                role="member",
                status="active",
                display_name="Alice",
            ),
            ProblemListItem(list_id=plist.id, problem_id=prob.id, position=0),
        ]
    )
    await db_session.commit()

    # Create plan with empty user_ids -> include_all_members=True
    plan_resp = await plan_api_client.post(
        f"/api/v1/orgs/{org.id}/plans",
        json={"title": "全员动态计划", "list_ids": [plist.id], "user_ids": []},
    )
    assert plan_resp.status_code == 201
    plan_id = plan_resp.json()["id"]
    assert plan_resp.json()["include_all_members"] is True

    # Matrix initially has 1 member (Alice)
    m1 = (await plan_api_client.get(f"/api/v1/plans/{plan_id}/matrix")).json()
    assert [m["user_id"] for m in m1["members"]] == [alice_id]

    # Bob joins the org AFTER the plan was created
    db_session.add(
        OrgMembership(
            org_id=org.id,
            user_id=bob_id,
            role="member",
            status="active",
            display_name="Bob",
        )
    )
    await db_session.commit()

    # Bob now automatically sees the plan in org plans AND appears in the matrix
    await plan_api_client.post(
        "/api/v1/auth/login", json={"username": "bob", "password": "bobpw"}
    )
    bob_plans = (await plan_api_client.get(f"/api/v1/orgs/{org.id}/plans")).json()
    assert len(bob_plans) == 1
    assert bob_plans[0]["id"] == plan_id
    assert bob_plans[0]["member_count"] == 2

    m2 = (await plan_api_client.get(f"/api/v1/plans/{plan_id}/matrix")).json()
    assert {m["user_id"] for m in m2["members"]} == {alice_id, bob_id}
