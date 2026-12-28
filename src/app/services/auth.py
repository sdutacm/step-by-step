from __future__ import annotations

from collections.abc import Callable

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.errors import AppError
from app.core.security import get_credential_cipher
from app.db.base import utcnow
from app.db.models import RemoteSession, User
from remote.crypto import CredentialCipher
from remote.exceptions import AuthError, RemoteError
from remote.models import PasswordCredentials, Platform, SessionKey, SessionState
from remote.platforms.sdut import SDUTAdapter
from remote.store import InMemorySessionStore, SessionStore

SDUTAdapterFactory = Callable[[SessionStore, CredentialCipher], SDUTAdapter]


def default_sdut_adapter_factory(store: SessionStore, cipher: CredentialCipher) -> SDUTAdapter:
    return SDUTAdapter(store=store, cipher=cipher)


async def authenticate_with_sdut(
    db: AsyncSession,
    *,
    username: str,
    password: str,
    adapter_factory: SDUTAdapterFactory = default_sdut_adapter_factory,
) -> User:
    """Verify credentials against SDUTOJ, upsert/activate User, and persist encrypted session."""
    clean_username = username.strip()
    if not clean_username or not password:
        raise AppError(400, "INVALID_INPUT", "请输入 SDUTOJ 用户名和密码")

    cipher = get_credential_cipher()
    ephemeral_store = InMemorySessionStore()
    adapter = adapter_factory(ephemeral_store, cipher)

    try:
        async with adapter:
            state: SessionState = await adapter.login(
                "pending",
                PasswordCredentials(
                    username=clean_username,
                    password=SecretStr(password),
                ),
                persist_credentials=True,
            )
    except AuthError as exc:
        raise AppError(401, "INVALID_CREDENTIALS", "SDUTOJ 用户名或密码错误") from exc
    except RemoteError as exc:
        raise AppError(
            502,
            "UPSTREAM_SDUT_ERROR",
            "无法连接 SDUTOJ 登录服务，请稍后重试",
            detail=str(exc),
        ) from exc

    canonical_username = (state.handle or clean_username).strip()
    sdut_user_id = state.extra.get("sdut_user_id")
    remote_nickname = str(state.extra.get("nickname") or "").strip()
    remote_avatar = state.extra.get("avatar")

    # Find existing user by sdut_username (or fallback to sdut_user_id)
    stmt = select(User).where(User.sdut_username == canonical_username)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None and canonical_username != clean_username:
        user = (
            await db.execute(select(User).where(User.sdut_username == clean_username))
        ).scalar_one_or_none()
    if user is None and sdut_user_id is not None:
        user = (
            await db.execute(select(User).where(User.sdut_user_id == int(sdut_user_id)))
        ).scalar_one_or_none()

    now = utcnow()
    is_superadmin = (
        canonical_username.lower() in settings.superadmin_username_set
        or clean_username.lower() in settings.superadmin_username_set
    )

    if user is None:
        user = User(
            sdut_username=canonical_username,
            sdut_user_id=int(sdut_user_id) if sdut_user_id is not None else None,
            nickname=remote_nickname or canonical_username,
            avatar_url=str(remote_avatar) if remote_avatar else None,
            status="active",
            is_superadmin=is_superadmin,
            last_login_at=now,
        )
        db.add(user)
        await db.flush()
    else:
        if user.status == "disabled":
            raise AppError(403, "USER_DISABLED", "该账号已被停用，请联系管理员")
        user.sdut_username = canonical_username
        if sdut_user_id is not None:
            user.sdut_user_id = int(sdut_user_id)
        if not user.nickname and remote_nickname:
            user.nickname = remote_nickname
        elif not user.nickname:
            user.nickname = canonical_username
        if remote_avatar:
            user.avatar_url = str(remote_avatar)
        if user.status == "placeholder":
            user.status = "active"
        if is_superadmin:
            user.is_superadmin = True
        user.last_login_at = now
        user.updated_at = now

    # Re-key and upsert SDUTOJ remote_sessions in the same DB transaction
    persisted_state = state.model_copy(
        update={
            "key": SessionKey(user_id=str(user.id), platform=Platform.SDUT),
            "handle": canonical_username,
            "updated_at": now,
        }
    )
    payload_json = persisted_state.model_dump_json()

    existing_session = (
        await db.execute(
            select(RemoteSession).where(
                RemoteSession.user_id == user.id,
                RemoteSession.platform == Platform.SDUT.value,
            )
        )
    ).scalar_one_or_none()

    if existing_session is None:
        db.add(
            RemoteSession(
                user_id=user.id,
                platform=Platform.SDUT.value,
                handle=canonical_username,
                auth_mode=persisted_state.auth_mode,
                payload=payload_json,
                is_valid=True,
                updated_at=now,
            )
        )
    else:
        existing_session.handle = canonical_username
        existing_session.auth_mode = persisted_state.auth_mode
        existing_session.payload = payload_json
        existing_session.is_valid = True
        existing_session.updated_at = now

    await db.commit()
    await db.refresh(user)
    return user
