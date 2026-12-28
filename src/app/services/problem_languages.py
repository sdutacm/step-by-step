from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.remote_factory import AdapterFactory, problem_to_ref
from remote.models import LanguageOption, Platform

DEFAULT_LANGUAGES_TTL_SECONDS = 3600.0

# Platforms whose available languages can vary per problem.
_PER_PROBLEM_LANGUAGE_PLATFORMS: frozenset[Platform] = frozenset({Platform.LIGHTOJ})


@dataclass(frozen=True)
class _CacheEntry:
    languages: tuple[LanguageOption, ...]
    expires_at: float


_cache: dict[tuple[str, str], _CacheEntry] = {}
_locks: dict[tuple[str, str], asyncio.Lock] = {}


def _cache_key(platform: Platform, remote_problem_key: str) -> tuple[str, str]:
    if platform in _PER_PROBLEM_LANGUAGE_PLATFORMS:
        return (platform.value, remote_problem_key)
    return (platform.value, "*")


def clear_languages_cache() -> None:
    """Clear the in-memory language options cache (primarily for tests)."""
    _cache.clear()
    _locks.clear()


async def get_problem_languages(
    *,
    platform: Platform,
    remote_problem_key: str,
    adapter_factory: AdapterFactory,
    session_factory: async_sessionmaker[AsyncSession],
    ttl_seconds: float = DEFAULT_LANGUAGES_TTL_SECONDS,
) -> list[LanguageOption]:
    key = _cache_key(platform, remote_problem_key)
    now = time.monotonic()
    entry = _cache.get(key)
    if entry is not None and entry.expires_at > now:
        return list(entry.languages)

    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        now = time.monotonic()
        entry = _cache.get(key)
        if entry is not None and entry.expires_at > now:
            return list(entry.languages)

        ref = problem_to_ref(platform.value, remote_problem_key)
        adapter = adapter_factory(platform, session_factory)
        async with adapter:
            langs = await adapter.list_languages(problem=ref)

        if langs:
            _cache[key] = _CacheEntry(
                languages=tuple(langs),
                expires_at=time.monotonic() + ttl_seconds,
            )
        return list(langs)
