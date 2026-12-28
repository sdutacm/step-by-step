"""Opt-in live integration smoke tests (run manually with `uv run pytest -m live -v -s`)."""

from __future__ import annotations

import os

import pytest
from dotenv import load_dotenv

from remote import (
    ChallengeRequiredError,
    CodeforcesApiCredentials,
    CredentialCipher,
    InMemorySessionStore,
    PasswordCredentials,
    Platform,
    PTAProblemRef,
    default_registry,
)

load_dotenv()

pytestmark = pytest.mark.live


@pytest.mark.asyncio
async def test_live_sdut() -> None:
    user = os.getenv("SDUTOJ_USER")
    password = os.getenv("SDUTOJ_PASS")
    if not user or not password:
        pytest.skip("SDUTOJ_USER / SDUTOJ_PASS not set")

    store = InMemorySessionStore()
    async with default_registry.create(Platform.SDUT, store=store) as adapter:
        state = await adapter.login(
            "live-u",
            PasswordCredentials(username=user, password=password),
        )
        assert state.handle
        assert await adapter.check_session("live-u") is True
        langs = await adapter.list_languages()
        assert len(langs) > 0
        subs = await adapter.list_submissions("live-u", limit=5)
        assert isinstance(subs, list)


@pytest.mark.asyncio
async def test_live_hdu() -> None:
    user = os.getenv("HDU_USER")
    password = os.getenv("HDU_PASS")
    if not user or not password:
        pytest.skip("HDU_USER / HDU_PASS not set")

    store = InMemorySessionStore()
    async with default_registry.create(Platform.HDU, store=store) as adapter:
        try:
            state = await adapter.login(
                "live-u",
                PasswordCredentials(username=user, password=password),
            )
        except ChallengeRequiredError as exc:
            pytest.skip(f"HDU triggered /verify.php verification as expected: {exc}")
        assert state.handle
        assert await adapter.check_session("live-u") is True
        subs = await adapter.list_submissions("live-u", limit=5)
        assert isinstance(subs, list)


@pytest.mark.asyncio
async def test_live_openjudge() -> None:
    user = os.getenv("OPENJUDGE_USER")
    password = os.getenv("OPENJUDGE_PASS")
    if not user or not password:
        pytest.skip("OPENJUDGE_USER / OPENJUDGE_PASS not set")

    store = InMemorySessionStore()
    async with default_registry.create(Platform.OPENJUDGE, store=store) as adapter:
        state = await adapter.login(
            "live-u",
            PasswordCredentials(username=user, password=password),
        )
        assert state.handle
        assert await adapter.check_session("live-u") is True
        subs = await adapter.list_submissions("live-u", limit=5)
        assert isinstance(subs, list)


@pytest.mark.asyncio
async def test_live_pta() -> None:
    user = os.getenv("PTA_USER")
    password = os.getenv("PTA_PASS")
    if not user or not password:
        pytest.skip("PTA_USER / PTA_PASS not set")

    store = InMemorySessionStore()
    async with default_registry.create(Platform.PTA, store=store) as adapter:
        try:
            state = await adapter.login(
                "live-u",
                PasswordCredentials(username=user, password=password),
            )
        except ChallengeRequiredError as exc:
            pytest.skip(f"PTA triggered interactive CAPTCHA/slider as expected: {exc}")
        assert state.handle
        assert await adapter.check_session("live-u") is True
        prob = PTAProblemRef(
            problem_set_id="91827364500",
            problem_set_problem_id="91827368613",
        )
        subs = await adapter.list_submissions("live-u", problem=prob, limit=5)
        assert isinstance(subs, list)


@pytest.mark.asyncio
async def test_live_codeforces() -> None:
    api_key = os.getenv("CODEFORCES_KEY")
    api_secret = os.getenv("CODEFORCES_SEC")
    handle = os.getenv("CODEFORCES_HANDLE") or "tourist"
    if not api_key or not api_secret:
        pytest.skip("CODEFORCES_KEY / CODEFORCES_SEC not set")

    store = InMemorySessionStore()
    cipher = CredentialCipher(CredentialCipher.generate_key())
    async with default_registry.create(
        Platform.CODEFORCES,
        store=store,
        cipher=cipher,
    ) as adapter:
        await adapter.login(
            "live-u",
            CodeforcesApiCredentials(
                handle=handle,
                api_key=api_key,
                api_secret=api_secret,
            ),
        )
        assert await adapter.check_session("live-u") is True
        subs = await adapter.list_submissions("live-u", limit=5)
        assert len(subs) > 0


@pytest.mark.asyncio
async def test_live_uva() -> None:
    user = os.getenv("UVA_USER")
    password = os.getenv("UVA_PASS")
    if not user or not password:
        pytest.skip("UVA_USER / UVA_PASS not set")

    store = InMemorySessionStore()
    async with default_registry.create(Platform.UVA, store=store) as adapter:
        state = await adapter.login(
            "live-u",
            PasswordCredentials(username=user, password=password),
        )
        assert state.handle
        assert await adapter.check_session("live-u") is True
        subs = await adapter.list_submissions("live-u", limit=5)
        assert isinstance(subs, list)
