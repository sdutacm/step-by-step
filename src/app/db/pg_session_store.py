from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.db.models import RemoteSession
from remote.models import SessionKey, SessionState


class DatabaseSessionStore:
    """PostgreSQL/SQLAlchemy implementation of remote.store.SessionStore."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _parse_user_id(raw_user_id: str) -> int:
        return int(raw_user_id)

    async def load(self, key: SessionKey) -> SessionState | None:
        user_id = self._parse_user_id(key.user_id)
        async with self._session_factory() as db:
            stmt = select(RemoteSession).where(
                RemoteSession.user_id == user_id,
                RemoteSession.platform == key.platform.value,
            )
            row = (await db.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            return SessionState.model_validate_json(row.payload)

    async def save(self, state: SessionState) -> None:
        user_id = self._parse_user_id(state.key.user_id)
        payload = state.model_dump_json()
        now = utcnow()
        async with self._session_factory() as db:
            stmt = select(RemoteSession).where(
                RemoteSession.user_id == user_id,
                RemoteSession.platform == state.key.platform.value,
            )
            existing = (await db.execute(stmt)).scalar_one_or_none()
            if existing is None:
                db.add(
                    RemoteSession(
                        user_id=user_id,
                        platform=state.key.platform.value,
                        handle=state.handle,
                        auth_mode=state.auth_mode,
                        payload=payload,
                        is_valid=True,
                        updated_at=now,
                    )
                )
            else:
                existing.handle = state.handle
                existing.auth_mode = state.auth_mode
                existing.payload = payload
                existing.is_valid = True
                existing.updated_at = now
            await db.commit()

    async def delete(self, key: SessionKey) -> None:
        user_id = self._parse_user_id(key.user_id)
        async with self._session_factory() as db:
            await db.execute(
                delete(RemoteSession).where(
                    RemoteSession.user_id == user_id,
                    RemoteSession.platform == key.platform.value,
                )
            )
            await db.commit()
