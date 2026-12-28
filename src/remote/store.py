from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path
from typing import Protocol

from remote.models import Credentials, SessionKey, SessionState


class SessionStore(Protocol):
    """Abstract persistence interface for per-user, per-platform login sessions."""

    async def load(self, key: SessionKey) -> SessionState | None: ...

    async def save(self, state: SessionState) -> None: ...

    async def delete(self, key: SessionKey) -> None: ...


class CredentialProvider(Protocol):
    """Optional external provider for retrieving user credentials on session refresh."""

    async def get_credentials(self, key: SessionKey) -> Credentials | None: ...


class InMemorySessionStore:
    """In-memory SessionStore intended for tests and ephemeral runs."""

    def __init__(self) -> None:
        self._data: dict[SessionKey, str] = {}
        self._lock = asyncio.Lock()

    async def load(self, key: SessionKey) -> SessionState | None:
        async with self._lock:
            raw = self._data.get(key)
        if raw is None:
            return None
        return SessionState.model_validate_json(raw)

    async def save(self, state: SessionState) -> None:
        raw = state.model_dump_json()
        async with self._lock:
            self._data[state.key] = raw

    async def delete(self, key: SessionKey) -> None:
        async with self._lock:
            self._data.pop(key, None)


class LocalSQLiteSessionStore:
    """Default local SQLite SessionStore for CLI usage and development."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def _ensure_table_sync(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS remote_sessions (
                    user_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, platform)
                )
                """
            )
            conn.commit()

    async def _ensure_initialized(self) -> None:
        if not self._initialized:
            await asyncio.to_thread(self._ensure_table_sync)
            self._initialized = True

    def _load_sync(self, user_id: str, platform: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM remote_sessions WHERE user_id = ? AND platform = ?",
                (user_id, platform),
            ).fetchone()
        return row[0] if row is not None else None

    def _save_sync(self, user_id: str, platform: str, payload: str, updated_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO remote_sessions (user_id, platform, payload, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, platform) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (user_id, platform, payload, updated_at),
            )
            conn.commit()

    def _delete_sync(self, user_id: str, platform: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM remote_sessions WHERE user_id = ? AND platform = ?",
                (user_id, platform),
            )
            conn.commit()

    async def load(self, key: SessionKey) -> SessionState | None:
        async with self._lock:
            await self._ensure_initialized()
            raw = await asyncio.to_thread(self._load_sync, key.user_id, key.platform.value)
        if raw is None:
            return None
        return SessionState.model_validate_json(raw)

    async def save(self, state: SessionState) -> None:
        raw = state.model_dump_json()
        updated_at = state.updated_at.isoformat()
        async with self._lock:
            await self._ensure_initialized()
            await asyncio.to_thread(
                self._save_sync,
                state.key.user_id,
                state.key.platform.value,
                raw,
                updated_at,
            )

    async def delete(self, key: SessionKey) -> None:
        async with self._lock:
            await self._ensure_initialized()
            await asyncio.to_thread(self._delete_sync, key.user_id, key.platform.value)
