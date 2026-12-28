from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.crypto import CredentialCipher
from remote.exceptions import (
    ConfigurationError,
    InvalidCredentialsError,
    RateLimitedError,
    UnsupportedOperationError,
)
from remote.models import (
    CodeforcesApiCredentials,
    CodeforcesProblemRef,
    PasswordCredentials,
    Platform,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.codeforces import CodeforcesAdapter, sign_cf_params
from remote.store import InMemorySessionStore


def test_sign_cf_params_matches_official_spec() -> None:
    params = sign_cf_params(
        "contest.hacks",
        {"contestId": 566},
        api_key="xxx",
        api_secret="yyy",
        rand="123456",
        timestamp=1700000000,
    )
    expected_payload = "123456/contest.hacks?apiKey=xxx&contestId=566&time=1700000000#yyy"
    expected_sig = "123456" + hashlib.sha512(expected_payload.encode("utf-8")).hexdigest()
    assert params["apiKey"] == "xxx"
    assert params["time"] == "1700000000"
    assert params["apiSig"] == expected_sig


@pytest.mark.asyncio
async def test_cf_login_requires_cf_credentials_and_cipher() -> None:
    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)

    async with CodeforcesAdapter(store=store, config=cfg) as adapter:
        with pytest.raises(InvalidCredentialsError):
            await adapter.login("u1", PasswordCredentials(username="a", password="b"))

        with pytest.raises(ConfigurationError):
            await adapter.login(
                "u1",
                CodeforcesApiCredentials(handle="tourist", api_key="k", api_secret="s"),
            )


@pytest.mark.asyncio
async def test_cf_signed_login_gym_list_and_get_submission() -> None:
    seen_paths: list[tuple[str, dict[str, str]]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_paths.append((request.url.path, dict(request.url.params)))
        assert "apiKey" in request.url.params
        assert "time" in request.url.params
        assert "apiSig" in request.url.params

        if request.url.path.endswith("/user.status"):
            return httpx2.Response(
                200,
                json={
                    "status": "OK",
                    "result": [
                        {
                            "id": 999001,
                            "contestId": 55,
                            "creationTimeSeconds": 1735300000,
                            "problem": {"contestId": 55, "index": "D"},
                            "author": {"members": [{"handle": "alice"}]},
                            "programmingLanguage": "GNU C++20 (64)",
                            "verdict": "OK",
                            "timeConsumedMillis": 124,
                            "memoryConsumedBytes": 16384 * 1024,
                        }
                    ],
                },
            )
        if request.url.path.endswith("/contest.status"):
            return httpx2.Response(
                200,
                json={
                    "status": "OK",
                    "result": [
                        {
                            "id": 888002,
                            "contestId": 101242,
                            "creationTimeSeconds": 1735305000,
                            "problem": {"contestId": 101242, "index": "E"},
                            "author": {"members": [{"handle": "alice"}]},
                            "programmingLanguage": "GNU C++20 (64)",
                            "verdict": "WRONG_ANSWER",
                            "timeConsumedMillis": 46,
                            "memoryConsumedBytes": 2048 * 1024,
                        },
                        {
                            "id": 888001,
                            "contestId": 101242,
                            "creationTimeSeconds": 1735301000,
                            "problem": {"contestId": 101242, "index": "A"},
                            "author": {"members": [{"handle": "alice"}]},
                            "programmingLanguage": "GNU C++20 (64)",
                            "verdict": "OK",
                            "timeConsumedMillis": 15,
                            "memoryConsumedBytes": 1024 * 1024,
                        },
                    ],
                },
            )
        return httpx2.Response(404)

    store = InMemorySessionStore()
    cipher = CredentialCipher(CredentialCipher.generate_key())
    cfg = PlatformConfig(min_interval_sec=0.0)
    creds = CodeforcesApiCredentials(handle="alice", api_key="key1", api_secret="sec1")

    async with CodeforcesAdapter(
        store=store,
        config=cfg,
        cipher=cipher,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        state = await adapter.login("u1", creds)
        assert state.handle == "alice"
        assert state.encrypted_credentials is not None
        assert "sec1" not in state.encrypted_credentials

        assert await adapter.check_session("u1") is True

        # TRACK_ONLY rejects submit
        with pytest.raises(UnsupportedOperationError):
            await adapter.submit(
                "u1",
                SubmissionRequest(
                    problem=CodeforcesProblemRef(contest_id=101242, index="E"),
                    language_id="91",
                    code="int main() {}",
                ),
            )

        # List gym problem submissions via contest.status
        gym_ref = CodeforcesProblemRef(contest_id=101242, index="E")
        subs = await adapter.list_submissions("u1", problem=gym_ref, limit=10)
        assert len(subs) == 1
        assert subs[0].run_id == "888002"
        assert subs[0].verdict == Verdict.WA
        assert subs[0].memory_kb == 2048
        assert subs[0].url == "https://codeforces.com/gym/101242/submission/888002"

        # Single get_submission
        one = await adapter.get_submission("u1", "888002", problem=gym_ref)
        assert one.run_id == "888002"
        assert one.time_ms == 46

        # List general user submissions with since filter
        recent = await adapter.list_submissions(
            "u1",
            since=datetime.fromtimestamp(1735290000, tz=UTC),
            limit=5,
        )
        assert len(recent) == 1
        assert recent[0].verdict == Verdict.AC
        assert recent[0].url == "https://codeforces.com/contest/55/submission/999001"
        assert recent[0].platform == Platform.CODEFORCES

        langs = await adapter.list_languages()
        assert len(langs) > 0


@pytest.mark.asyncio
async def test_cf_api_errors_mapped_correctly() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.params.get("handle") == "bad":
            return httpx2.Response(
                400,
                json={"status": "FAILED", "comment": "apiKey: Incorrect apiKey"},
            )
        return httpx2.Response(
            400,
            json={"status": "FAILED", "comment": "Call limit exceeded"},
        )

    store = InMemorySessionStore()
    cipher = CredentialCipher(CredentialCipher.generate_key())
    cfg = PlatformConfig(min_interval_sec=0.0, max_retries=0)

    async with CodeforcesAdapter(
        store=store,
        config=cfg,
        cipher=cipher,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        with pytest.raises(InvalidCredentialsError):
            await adapter.login(
                "u1",
                CodeforcesApiCredentials(handle="bad", api_key="k", api_secret="s"),
            )
        with pytest.raises(RateLimitedError):
            await adapter.login(
                "u2",
                CodeforcesApiCredentials(handle="rate", api_key="k", api_secret="s"),
            )
