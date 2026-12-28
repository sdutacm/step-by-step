from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_user
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.api.schemas.problems import BindRemoteAccountRequest, RemoteBindingDetailResponse
from app.core.errors import AppError
from app.db.models import RemoteSession, User
from app.db.session import get_db
from app.services.remote_factory import (
    MVP_PLATFORMS,
    AdapterFactory,
    parse_mvp_platform,
)
from app.services.sync import sync_user_platform
from remote.exceptions import AuthError, RemoteError, UnsupportedOperationError
from remote.models import (
    Capability,
    CodeforcesApiCredentials,
    CookieCredentials,
    PasswordCredentials,
    Platform,
)
from remote.registry import default_registry

router = APIRouter(prefix="/remote/bindings", tags=["remote-bindings"])

_PLATFORM_META: dict[Platform, tuple[str, list[str]]] = {
    Platform.SDUT: ("SDUTOJ", ["password", "cookie"]),
    Platform.OPENJUDGE: ("OpenJudge", ["password", "cookie"]),
    Platform.CODEFORCES: ("Codeforces / Gym", ["cf_api"]),
}


def _build_binding_response(
    platform: Platform, row: RemoteSession | None
) -> RemoteBindingDetailResponse:
    label, auth_modes = _PLATFORM_META[platform]
    adapter_cls = default_registry.get_class(platform)
    supports_direct = Capability.DIRECT_SUBMIT in adapter_cls.capabilities
    if row is None:
        return RemoteBindingDetailResponse(
            platform=platform.value,
            label=label,
            supports_direct_submit=supports_direct,
            auth_modes=auth_modes,
            is_bound=False,
        )
    return RemoteBindingDetailResponse(
        platform=platform.value,
        label=label,
        supports_direct_submit=supports_direct,
        auth_modes=auth_modes,
        is_bound=True,
        handle=row.handle,
        auth_mode=row.auth_mode,
        is_valid=row.is_valid,
        last_synced_at=row.last_synced_at,
        last_sync_error=row.last_sync_error,
    )


@router.get("", response_model=list[RemoteBindingDetailResponse])
async def list_remote_bindings(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[RemoteBindingDetailResponse]:
    rows = (
        await db.execute(select(RemoteSession).where(RemoteSession.user_id == current_user.id))
    ).scalars().all()
    by_platform = {row.platform: row for row in rows}
    return [_build_binding_response(p, by_platform.get(p.value)) for p in MVP_PLATFORMS]


@router.post("/{platform_name}", response_model=RemoteBindingDetailResponse)
async def bind_remote_account(
    platform_name: str,
    payload: BindRemoteAccountRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> RemoteBindingDetailResponse:
    platform = parse_mvp_platform(platform_name)
    adapter = adapter_factory(platform, session_factory)

    try:
        async with adapter:
            if payload.auth_mode == "password":
                if not payload.username or not payload.password:
                    raise AppError(400, "INVALID_CREDENTIALS_INPUT", "请填写用户名和密码")
                await adapter.login(
                    str(current_user.id),
                    PasswordCredentials(
                        username=payload.username.strip(),
                        password=SecretStr(payload.password),
                    ),
                    persist_credentials=payload.persist_credentials,
                )
            elif payload.auth_mode == "cookie":
                if not payload.raw_curl and not payload.cookies:
                    raise AppError(400, "INVALID_COOKIE_INPUT", "请提供 cURL 命令或 Cookie")
                await adapter.import_session(
                    str(current_user.id),
                    CookieCredentials(
                        cookies=payload.cookies,
                        headers=payload.headers,
                        raw_curl=SecretStr(payload.raw_curl) if payload.raw_curl else None,
                    ),
                )
            elif payload.auth_mode == "cf_api":
                if not payload.handle or not payload.api_key or not payload.api_secret:
                    raise AppError(
                        400,
                        "INVALID_CF_API_INPUT",
                        "Codeforces 绑定需要提供 Handle、API Key 和 API Secret",
                    )
                await adapter.login(
                    str(current_user.id),
                    CodeforcesApiCredentials(
                        handle=payload.handle.strip(),
                        api_key=SecretStr(payload.api_key.strip()),
                        api_secret=SecretStr(payload.api_secret.strip()),
                    ),
                    persist_credentials=True,
                )
    except AppError:
        raise
    except AuthError as exc:
        raise AppError(401, "REMOTE_AUTH_FAILED", f"远程平台验证失败：{exc}") from exc
    except UnsupportedOperationError as exc:
        raise AppError(400, "UNSUPPORTED_AUTH_MODE", str(exc)) from exc
    except RemoteError as exc:
        raise AppError(502, "REMOTE_BIND_FAILED", f"连接远程平台失败：{exc}") from exc

    row = (
        await db.execute(
            select(RemoteSession).where(
                RemoteSession.user_id == current_user.id,
                RemoteSession.platform == platform.value,
            )
        )
    ).scalar_one_or_none()
    return _build_binding_response(platform, row)


@router.post("/{platform_name}/check", response_model=RemoteBindingDetailResponse)
async def check_remote_binding(
    platform_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> RemoteBindingDetailResponse:
    platform = parse_mvp_platform(platform_name)
    row = (
        await db.execute(
            select(RemoteSession).where(
                RemoteSession.user_id == current_user.id,
                RemoteSession.platform == platform.value,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(404, "REMOTE_BINDING_NOT_FOUND", "尚未绑定该平台账号")

    adapter = adapter_factory(platform, session_factory)
    try:
        async with adapter:
            valid = await adapter.check_session(str(current_user.id))
    except RemoteError as exc:
        row.is_valid = False
        row.last_sync_error = str(exc)
        await db.commit()
        return _build_binding_response(platform, row)

    row.is_valid = valid
    if valid:
        row.last_sync_error = None
    await db.commit()
    await db.refresh(row)
    return _build_binding_response(platform, row)


@router.delete("/{platform_name}")
async def unbind_remote_account(
    platform_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool]:
    platform = parse_mvp_platform(platform_name)
    await db.execute(
        delete(RemoteSession).where(
            RemoteSession.user_id == current_user.id,
            RemoteSession.platform == platform.value,
        )
    )
    await db.commit()
    return {"ok": True}


@router.post("/{platform_name}/sync")
async def sync_my_remote_binding(
    platform_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    full: bool = False,
) -> dict[str, int]:
    platform = parse_mvp_platform(platform_name)
    synced = await sync_user_platform(
        db,
        user_id=current_user.id,
        platform=platform,
        session_factory=session_factory,
        adapter_factory=adapter_factory,
        enforce_cooldown=True,
        full=full,
    )
    return {"synced_submissions": synced}
