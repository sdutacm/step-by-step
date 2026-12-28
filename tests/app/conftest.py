from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx
import httpx2
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.api.routers.auth import get_sdut_adapter_factory
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from remote.crypto import CredentialCipher
from remote.platforms.sdut import SDUTAdapter
from remote.store import SessionStore


def make_mock_sdut_transport(valid_users: dict[str, dict[str, object]]) -> httpx2.MockTransport:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/api/getSession"):
            return httpx2.Response(
                200,
                json={"success": True, "data": None},
                headers={"set-cookie": "csrfToken=test-csrf-token; Path=/"},
            )
        if request.url.path.endswith("/api/login"):
            body = json.loads(request.content.decode("utf-8"))
            login_name = body.get("loginName")
            password = body.get("password")
            info = valid_users.get(login_name)
            if info and info["password"] == password:
                return httpx2.Response(
                    200,
                    json={
                        "success": True,
                        "data": {
                            "userId": info["userId"],
                            "username": login_name,
                            "nickname": info.get("nickname", login_name),
                            "avatar": info.get("avatar"),
                        },
                    },
                    headers={"set-cookie": "EGG_SESS=mock-sess; Path=/"},
                )
            return httpx2.Response(
                200,
                json={"success": False, "code": 1001, "msg": "Invalid username or password"},
            )
        return httpx2.Response(404, json={"success": False})

    return httpx2.MockTransport(handler)


@pytest.fixture
async def db_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with db_session_factory() as session:
        yield session


@pytest.fixture
def mock_sdut_users() -> dict[str, dict[str, object]]:
    return {
        "alice": {
            "password": "secret",
            "userId": 1001,
            "nickname": "Alice Wonderland",
            "avatar": "https://oj.sdutacm.cn/avatar/alice.png",
        },
        "rootadmin": {
            "password": "admin-password",
            "userId": 1,
            "nickname": "Root Admin",
            "avatar": None,
        },
    }


@pytest.fixture
async def api_client(
    db_session_factory: async_sessionmaker[AsyncSession],
    mock_sdut_users: dict[str, dict[str, object]],
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    transport = make_mock_sdut_transport(mock_sdut_users)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with db_session_factory() as session:
            yield session

    def override_adapter_factory(store: SessionStore, cipher: CredentialCipher) -> SDUTAdapter:
        return SDUTAdapter(store=store, cipher=cipher, transport=transport)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_sdut_adapter_factory] = lambda: override_adapter_factory

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client
