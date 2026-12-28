from __future__ import annotations

import re
from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.core.security import get_credential_cipher
from app.db.pg_session_store import DatabaseSessionStore
from app.db.session import async_session_factory
from remote.base import BaseAdapter
from remote.models import (
    CodeforcesProblemRef,
    OpenJudgeProblemRef,
    Platform,
    ProblemRef,
    SDUTProblemRef,
)
from remote.registry import default_registry

MVP_PLATFORMS: tuple[Platform, ...] = (
    Platform.SDUT,
    Platform.OPENJUDGE,
    Platform.CODEFORCES,
)

_CF_KEY_RE = re.compile(r"^(\d+)([A-Za-z][A-Za-z0-9]*)$")

AdapterFactory = Callable[[Platform, async_sessionmaker[AsyncSession]], BaseAdapter]


def parse_mvp_platform(raw: str) -> Platform:
    try:
        platform = Platform(raw.strip().lower())
    except ValueError as exc:
        raise AppError(400, "UNSUPPORTED_PLATFORM", f"不支持的平台: {raw}") from exc
    if platform not in MVP_PLATFORMS:
        raise AppError(400, "PLATFORM_NOT_ENABLED", f"平台 {platform.value} 暂未在当前版本开放")
    return platform


def default_adapter_factory(
    platform: Platform,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
) -> BaseAdapter:
    store = DatabaseSessionStore(session_factory)
    cipher = get_credential_cipher()
    return default_registry.create(platform, store=store, cipher=cipher)


def problem_to_ref(platform_str: str, remote_problem_key: str) -> ProblemRef:
    platform = Platform(platform_str)
    if platform == Platform.SDUT:
        return SDUTProblemRef(problem_id=int(remote_problem_key))
    if platform == Platform.OPENJUDGE:
        if ":" in remote_problem_key:
            group, pid = remote_problem_key.split(":", 1)
        else:
            group, pid = "practice", remote_problem_key
        return OpenJudgeProblemRef(group=group, problem_id=pid)
    if platform == Platform.CODEFORCES:
        match = _CF_KEY_RE.match(remote_problem_key.strip())
        if not match:
            raise ValueError(f"Invalid Codeforces key: {remote_problem_key!r}")
        return CodeforcesProblemRef(contest_id=int(match.group(1)), index=match.group(2).upper())
    raise ValueError(f"Unsupported platform: {platform_str!r}")


def ref_to_key(ref: ProblemRef) -> tuple[str, str]:
    if isinstance(ref, SDUTProblemRef):
        return Platform.SDUT.value, str(ref.problem_id)
    if isinstance(ref, OpenJudgeProblemRef):
        return Platform.OPENJUDGE.value, f"{ref.group}:{ref.problem_id}"
    if isinstance(ref, CodeforcesProblemRef):
        return Platform.CODEFORCES.value, f"{ref.contest_id}{ref.index.upper()}"
    raise ValueError(f"Unsupported ProblemRef: {ref!r}")
