from __future__ import annotations

import asyncio
from datetime import datetime

import pytest

from remote.base import BaseAdapter
from remote.crypto import CredentialCipher
from remote.exceptions import (
    ConfigurationError,
    SessionExpiredError,
    SubmitError,
    UnsupportedOperationError,
)
from remote.models import (
    Capability,
    CookieCredentials,
    Credentials,
    HDUProblemRef,
    LanguageOption,
    PasswordCredentials,
    Platform,
    ProblemRef,
    SDUTProblemRef,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    Verdict,
)
from remote.registry import AdapterRegistry
from remote.store import InMemorySessionStore


class FakeSubmitAdapter(BaseAdapter):
    platform = Platform.SDUT
    capabilities = frozenset(
        {Capability.PASSWORD_LOGIN, Capability.COOKIE_IMPORT, Capability.DIRECT_SUBMIT}
    )

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.login_calls = 0
        self.valid_token = "tok-1"
        self.verdict_sequence: list[Verdict] = [Verdict.AC]
        self._poll_idx = 0

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        self.login_calls += 1
        await asyncio.sleep(0.01)
        self.valid_token = f"tok-{self.login_calls}"
        assert isinstance(credentials, PasswordCredentials)
        return SessionState(
            key=key,
            auth_mode="password",
            handle=credentials.username,
            cookies={"token": self.valid_token},
        )

    async def _do_check_session(self, state: SessionState) -> bool:
        return state.cookies.get("token") == self.valid_token

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        if state.cookies.get("token") != self.valid_token:
            raise SessionExpiredError("stale token", platform=self.platform)
        return SubmissionReceipt(platform=self.platform, run_id="10001", problem=req.problem)

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        if state.cookies.get("token") != self.valid_token:
            raise SessionExpiredError("stale token", platform=self.platform)
        idx = min(self._poll_idx, len(self.verdict_sequence) - 1)
        self._poll_idx += 1
        v = self.verdict_sequence[idx]
        return SubmissionResult(
            platform=self.platform,
            run_id=run_id,
            problem=problem,
            verdict=v,
            raw_verdict=v.value,
        )

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        if state.cookies.get("token") != self.valid_token:
            raise SessionExpiredError("stale token", platform=self.platform)
        return []

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        return [LanguageOption(id="1", name="C++")]


class FakeTrackOnlyAdapter(FakeSubmitAdapter):
    platform = Platform.CODEFORCES
    capabilities = frozenset({Capability.TRACK_ONLY})


@pytest.mark.asyncio
async def test_login_persist_credentials_requires_cipher() -> None:
    store = InMemorySessionStore()
    async with FakeSubmitAdapter(store=store) as adapter:
        with pytest.raises(ConfigurationError):
            await adapter.login(
                "u1",
                PasswordCredentials(username="alice", password="pw"),
                persist_credentials=True,
            )


@pytest.mark.asyncio
async def test_auto_relogin_on_session_expired_and_concurrent_lock() -> None:
    store = InMemorySessionStore()
    cipher = CredentialCipher(CredentialCipher.generate_key())

    async with FakeSubmitAdapter(store=store, cipher=cipher) as adapter:
        await adapter.login(
            "u1",
            PasswordCredentials(username="alice", password="pw"),
            persist_credentials=True,
        )
        assert adapter.login_calls == 1

        # Simulate upstream invalidating the session token
        adapter.valid_token = "expired-upstream"

        req = SubmissionRequest(
            problem=SDUTProblemRef(problem_id=1000),
            language_id="1",
            code="int main() {}",
        )
        # Fire 3 concurrent submits; per-key lock should ensure only ONE relogin happens
        receipts = await asyncio.gather(
            adapter.submit("u1", req),
            adapter.submit("u1", req),
            adapter.submit("u1", req),
        )
        assert len(receipts) == 3
        assert adapter.login_calls == 2


@pytest.mark.asyncio
async def test_expired_session_without_credentials_raises() -> None:
    store = InMemorySessionStore()
    async with FakeSubmitAdapter(store=store) as adapter:
        await adapter.login(
            "u1",
            PasswordCredentials(username="alice", password="pw"),
            persist_credentials=False,
        )
        adapter.valid_token = "expired-upstream"

        with pytest.raises(SessionExpiredError):
            await adapter.list_submissions("u1")


@pytest.mark.asyncio
async def test_import_session_from_curl_and_check_session() -> None:
    store = InMemorySessionStore()
    async with FakeSubmitAdapter(store=store) as adapter:
        adapter.valid_token = "from-browser"
        state = await adapter.import_session(
            "u1",
            CookieCredentials(raw_curl="curl 'https://oj.test' -b 'token=from-browser'"),
        )
        assert state.cookies["token"] == "from-browser"
        assert await adapter.check_session("u1") is True


@pytest.mark.asyncio
async def test_wait_for_verdict_polls_until_final_and_times_out() -> None:
    store = InMemorySessionStore()
    async with FakeSubmitAdapter(store=store) as adapter:
        await adapter.login("u1", PasswordCredentials(username="alice", password="pw"))
        adapter.verdict_sequence = [Verdict.PENDING, Verdict.JUDGING, Verdict.AC]
        seen: list[Verdict] = []

        result = await adapter.wait_for_verdict(
            "u1",
            "10001",
            initial_interval=0.005,
            max_interval=0.01,
            timeout=1.0,
            on_update=lambda r: seen.append(r.verdict),
        )
        assert result.verdict == Verdict.AC
        assert seen == [Verdict.PENDING, Verdict.JUDGING, Verdict.AC]

        # Now test timeout when verdict never becomes final
        adapter._poll_idx = 0
        adapter.verdict_sequence = [Verdict.PENDING]
        with pytest.raises(TimeoutError):
            await adapter.wait_for_verdict(
                "u1",
                "10001",
                initial_interval=0.01,
                max_interval=0.01,
                timeout=0.03,
            )


@pytest.mark.asyncio
async def test_track_only_rejects_submit_and_platform_mismatch() -> None:
    store = InMemorySessionStore()
    async with FakeTrackOnlyAdapter(store=store) as cf_adapter:
        with pytest.raises(UnsupportedOperationError):
            await cf_adapter.submit(
                "u1",
                SubmissionRequest(
                    problem=SDUTProblemRef(problem_id=1000),
                    language_id="1",
                    code="",
                ),
            )

    async with FakeSubmitAdapter(store=store) as sdut_adapter:
        await sdut_adapter.login("u1", PasswordCredentials(username="alice", password="pw"))
        with pytest.raises(SubmitError):
            await sdut_adapter.submit(
                "u1",
                SubmissionRequest(
                    problem=HDUProblemRef(pid=2089),
                    language_id="1",
                    code="",
                ),
            )


def test_registry_register_and_create() -> None:
    registry = AdapterRegistry()
    registry.register(FakeSubmitAdapter)
    assert registry.platforms() == [Platform.SDUT]

    adapter = registry.create(Platform.SDUT, store=InMemorySessionStore())
    assert isinstance(adapter, FakeSubmitAdapter)

    with pytest.raises(ConfigurationError):
        registry.get_class(Platform.HDU)
