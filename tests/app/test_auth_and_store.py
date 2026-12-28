from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.db.models import Organization, OrgMembership, RemoteSession, User
from app.db.pg_session_store import DatabaseSessionStore
from remote.models import Platform, SessionKey, SessionState


async def test_health_endpoint(api_client: httpx.AsyncClient) -> None:
    resp = await api_client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_sdut_login_creates_user_and_persists_session(
    api_client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    resp = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "secret"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["sdut_username"] == "alice"
    assert body["sdut_user_id"] == 1001
    assert body["nickname"] == "Alice Wonderland"
    assert body["status"] == "active"
    assert body["is_superadmin"] is False
    assert len(body["remote_bindings"]) == 1
    assert body["remote_bindings"][0]["platform"] == "sdut"
    assert body["remote_bindings"][0]["handle"] == "alice"

    # Cookie works for /auth/me
    me_resp = await api_client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["sdut_username"] == "alice"

    # Profile endpoint returns resolved avatar, heatmap range, and stats
    prof_resp = await api_client.get("/api/v1/users/alice/profile")
    assert prof_resp.status_code == 200
    prof = prof_resp.json()
    assert prof["sdut_username"] == "alice"
    assert prof["avatar_url"] == "https://oj.sdutacm.cn/avatar/alice.png"
    assert prof["heatmap_start"] <= prof["heatmap_end"]

    # Verify DatabaseSessionStore can load the saved SDUT session
    store = DatabaseSessionStore(db_session_factory)
    loaded = await store.load(SessionKey(user_id=str(body["id"]), platform=Platform.SDUT))
    assert loaded is not None
    assert loaded.handle == "alice"
    assert loaded.encrypted_credentials is not None

    # Update nickname
    patch_resp = await api_client.patch("/api/v1/auth/me", json={"nickname": "Alice Updated"})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["nickname"] == "Alice Updated"

    # Logout clears cookie
    logout_resp = await api_client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 200
    unauth_resp = await api_client.get("/api/v1/auth/me")
    assert unauth_resp.status_code == 401
    assert unauth_resp.json()["error"]["code"] == "UNAUTHENTICATED"


async def test_sdut_login_failure_does_not_create_user(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    resp = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "wrong-password"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

    users = (await db_session.execute(select(User))).scalars().all()
    assert users == []


async def test_placeholder_user_activates_on_first_sdut_login(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    org = Organization(slug="acm-2026", name="ACM 2026")
    placeholder = User(sdut_username="alice", nickname="", status="placeholder")
    db_session.add_all([org, placeholder])
    await db_session.flush()
    db_session.add(
        OrgMembership(
            org_id=org.id,
            user_id=placeholder.id,
            role="member",
            status="active",
            display_name="张爱丽",
            student_id="20260001",
        )
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "secret"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == placeholder.id
    assert body["status"] == "active"
    assert body["nickname"] == "Alice Wonderland"
    assert len(body["organizations"]) == 1
    assert body["organizations"][0]["slug"] == "acm-2026"
    assert body["organizations"][0]["display_name"] == "张爱丽"


async def test_superadmin_guard_on_steps_sync(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")

    # Regular user gets 403
    await api_client.post("/api/v1/auth/login", json={"username": "alice", "password": "secret"})
    forbidden = await api_client.post("/api/v1/admin/steps/sync")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "SUPERADMIN_REQUIRED"

    # Superadmin succeeds
    login_admin = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "rootadmin", "password": "admin-password"},
    )
    assert login_admin.status_code == 200
    assert login_admin.json()["is_superadmin"] is True

    sync_resp = await api_client.post("/api/v1/admin/steps/sync")
    assert sync_resp.status_code == 200
    data = sync_resp.json()
    assert data["lists_synced"] == 8
    assert data["items_synced"] > 800

    # Superadmin can view scrape logs and see the steps_sync entry
    logs_resp = await api_client.get(
        "/api/v1/admin/scrape-logs", params={"category": "steps_sync"}
    )
    assert logs_resp.status_code == 200
    logs_data = logs_resp.json()
    assert logs_data["total"] == 1
    assert logs_data["items"][0]["status"] == "success"
    assert logs_data["items"][0]["sdut_username"] == "rootadmin"

    # Regular user gets 403 on scrape logs
    await api_client.post("/api/v1/auth/login", json={"username": "alice", "password": "secret"})
    assert (await api_client.get("/api/v1/admin/scrape-logs")).status_code == 403

    # Changing SUPERADMIN_USERNAMES promotes new admins and demotes removed ones
    from app.services.auth import sync_superadmins

    monkeypatch.setattr(settings, "superadmin_usernames", "alice")
    promoted, demoted = await sync_superadmins(db_session)
    assert (promoted, demoted) == (1, 1)

    relogin_old = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "rootadmin", "password": "admin-password"},
    )
    assert relogin_old.status_code == 200
    assert relogin_old.json()["is_superadmin"] is False

    relogin_alice = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "secret"},
    )
    assert relogin_alice.status_code == 200
    assert relogin_alice.json()["is_superadmin"] is True


async def test_database_session_store_crud(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with db_session_factory() as db:
        user = User(sdut_username="bob", nickname="Bob", status="active")
        db.add(user)
        await db.commit()
        user_id = user.id

    store = DatabaseSessionStore(db_session_factory)
    key = SessionKey(user_id=str(user_id), platform=Platform.OPENJUDGE)
    assert await store.load(key) is None

    state = SessionState(
        key=key,
        auth_mode="cookie",
        handle="bob_oj",
        cookies={"PHPSESSID": "abc123"},
    )
    await store.save(state)
    loaded = await store.load(key)
    assert loaded is not None
    assert loaded.handle == "bob_oj"
    assert loaded.cookies == {"PHPSESSID": "abc123"}

    # Update existing
    state.cookies["PHPSESSID"] = "xyz789"
    await store.save(state)
    reloaded = await store.load(key)
    assert reloaded is not None
    assert reloaded.cookies["PHPSESSID"] == "xyz789"

    # Delete
    await store.delete(key)
    assert await store.load(key) is None

    async with db_session_factory() as db:
        rows = (await db.execute(select(RemoteSession))).scalars().all()
        assert rows == []
