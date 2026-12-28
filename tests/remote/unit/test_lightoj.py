from __future__ import annotations

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import ChallengeRequiredError
from remote.models import (
    CookieCredentials,
    LightOJProblemRef,
    PasswordCredentials,
    Platform,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.lightoj import LightOJAdapter
from remote.store import InMemorySessionStore


@pytest.mark.asyncio
async def test_lightoj_password_login_challenge_cookie_fallback_and_submit() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        auth_hdr = request.headers.get("authorization", "")
        cookie = request.headers.get("cookie", "")
        authed = auth_hdr == "Bearer jwt_ok" or "loj_sid=ok" in cookie

        if path == "/api/v1/login":
            body = request.content.decode("utf-8")
            if "turnstile" in body:
                return httpx2.Response(
                    422,
                    json={"success": False, "errors": ["Turnstile verification failed"]},
                )
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "token": "jwt_ok",
                        "user": {"userHandleStr": "alice"},
                    },
                },
            )

        if path == "/api/v1/user":
            if authed:
                return httpx2.Response(
                    200,
                    json={"success": True, "data": {"user": {"userHandleStr": "alice"}}},
                )
            return httpx2.Response(401, json={"success": False})

        if path == "/api/v1/problem/greetings-from-lightoj/submission":
            if not authed:
                return httpx2.Response(401)
            return httpx2.Response(200, json={"success": True, "data": {"submissionId": 777123}})

        if path == "/api/v1/submission/777123":
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "submission": {
                            "submissionId": "777123",
                            "problemHandleStr": "greetings-from-lightoj",
                            "submissionStatusStr": "judged",
                            "verdictId": 1,
                            "maxCpuFloat": 8,
                            "maxMemoryInt": 1024,
                            "progLangStr": "c",
                            "created_at": "2026-12-28 02:30:00",
                        }
                    },
                },
            )

        if path == "/api/v1/problem/greetings-from-lightoj/my-submissions":
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "userSubmissions": {
                            "total": "1",
                            "data": [
                                {
                                    "submissionId": 777123,
                                    "problemHandleStr": "greetings-from-lightoj",
                                    "verdictStr": "Accepted",
                                    "executionTimeMs": 8,
                                    "memoryKb": 1024,
                                }
                            ],
                        }
                    },
                },
            )

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)
    prob = LightOJProblemRef(slug="greetings-from-lightoj")

    async with LightOJAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        with pytest.raises(ChallengeRequiredError):
            await adapter.login("u0", PasswordCredentials(username="turnstile", password="pw"))

        state = await adapter.login("u1", PasswordCredentials(username="alice", password="pw"))
        assert state.extra["access_token"] == "jwt_ok"
        assert await adapter.check_session("u1") is True

        state2 = await adapter.import_session(
            "u2",
            CookieCredentials(cookies={"loj_sid": "ok"}),
        )
        assert state2.handle == "alice"

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(problem=prob, language_id="cpp20", code="int main() {}"),
        )
        assert receipt.run_id == "777123"
        assert receipt.url == "https://lightoj.com/submission/777123"

        detail = await adapter.get_submission("u1", "777123")
        assert detail.platform == Platform.LIGHTOJ
        assert detail.verdict == Verdict.AC
        assert detail.time_ms == 8

        subs = await adapter.list_submissions("u1", problem=prob)
        assert len(subs) == 1
        assert subs[0].run_id == "777123"
