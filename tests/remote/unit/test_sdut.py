from __future__ import annotations

import json

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import (
    InvalidCredentialsError,
    ProblemNotFoundError,
    SessionExpiredError,
)
from remote.models import (
    PasswordCredentials,
    Platform,
    SDUTProblemRef,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.sdut import SDUTAdapter
from remote.store import InMemorySessionStore


@pytest.mark.asyncio
async def test_sdut_full_flow_login_submit_detail_list_languages() -> None:
    logged_in = False

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal logged_in
        path = request.url.path

        if path.endswith("/api/getSession"):
            if logged_in and "EGG_SESS=sess123" in request.headers.get("cookie", ""):
                return httpx2.Response(
                    200,
                    json={"success": True, "data": {"userId": 21060, "username": "MeiK"}},
                )
            return httpx2.Response(
                200,
                headers={"set-cookie": "csrfToken=csrf_abc; Path=/"},
                json={"success": True, "data": None},
            )

        assert request.headers.get("x-csrf-token") == "csrf_abc"
        body = json.loads(request.content.decode("utf-8"))

        if path.endswith("/api/login"):
            if body["loginName"] == "MeiK" and body["password"] == "good":
                logged_in = True
                return httpx2.Response(
                    200,
                    headers={"set-cookie": "EGG_SESS=sess123; Path=/; HttpOnly"},
                    json={"success": True, "data": {"userId": 21060, "username": "MeiK"}},
                )
            return httpx2.Response(
                200,
                json={"success": False, "code": 1002, "msg": "Invalid password"},
            )

        if path.endswith("/api/submitSolution"):
            assert body == {"problemId": 1000, "language": "C++", "code": "int main() {}"}
            return httpx2.Response(
                200,
                json={"success": True, "data": {"solutionId": 10147057}},
            )

        if path.endswith("/api/getSolutionDetail"):
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "solutionId": 10147057,
                        "result": 7,
                        "time": 0,
                        "memory": 0,
                        "language": "C++",
                        "compileInfo": "error: expected ';'",
                        "createdAt": "2026-12-27T17:03:26.000Z",
                        "problem": {"problemId": 1000},
                        "user": {"userId": 21060, "username": "MeiK"},
                    },
                },
            )

        if path.endswith("/api/getSolutionList"):
            assert body["userId"] == 21060
            assert body["problemId"] == 1000
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rows": [
                            {
                                "solutionId": 10147058,
                                "result": 1,
                                "time": 12,
                                "memory": 1200,
                                "language": "C++",
                                "createdAt": "2026-12-27T17:05:00.000Z",
                                "problem": {"problemId": 1000},
                                "user": {"userId": 21060, "username": "MeiK"},
                            }
                        ]
                    },
                },
            )

        if path.endswith("/api/getLanguageConfig"):
            return httpx2.Response(
                200,
                json={
                    "success": True,
                    "data": [
                        {"language": "C", "version": "gcc 9.4.0"},
                        {"language": "C++", "version": "g++ 9.4.0 gnu++17"},
                    ],
                },
            )

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)

    async with SDUTAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        with pytest.raises(InvalidCredentialsError):
            await adapter.login("u1", PasswordCredentials(username="MeiK", password="bad"))

        state = await adapter.login("u1", PasswordCredentials(username="MeiK", password="good"))
        assert state.handle == "MeiK"
        assert state.extra["sdut_user_id"] == 21060
        assert state.cookies["EGG_SESS"] == "sess123"
        assert await adapter.check_session("u1") is True

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(
                problem=SDUTProblemRef(problem_id=1000),
                language_id="C++",
                code="int main() {}",
            ),
        )
        assert receipt.run_id == "10147057"
        assert receipt.url == "https://oj.sdutacm.cn/onlinejudge3/solutions/10147057"

        detail = await adapter.get_submission("u1", "10147057")
        assert detail.platform == Platform.SDUT
        assert detail.verdict == Verdict.CE
        assert detail.compile_info == "error: expected ';'"

        rows = await adapter.list_submissions("u1", problem=SDUTProblemRef(problem_id=1000))
        assert len(rows) == 1
        assert rows[0].verdict == Verdict.AC
        assert rows[0].time_ms == 12
        assert rows[0].memory_kb == 1200

        langs = await adapter.list_languages()
        assert [lang.id for lang in langs] == ["C", "C++"]


@pytest.mark.asyncio
async def test_sdut_submit_error_mapping() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/api/getSession"):
            return httpx2.Response(
                200,
                headers={"set-cookie": "csrfToken=c1; Path=/"},
                json={"success": True, "data": {"userId": 1, "username": "u"}},
            )
        if request.url.path.endswith("/api/login"):
            return httpx2.Response(
                200,
                json={"success": True, "data": {"userId": 1, "username": "u"}},
            )
        body = json.loads(request.content.decode("utf-8"))
        if body["problemId"] == 9999:
            return httpx2.Response(200, json={"success": False, "msg": "Problem not found"})
        return httpx2.Response(200, json={"success": False, "code": 1, "msg": "Not logged in"})

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)
    async with SDUTAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        await adapter.login("u1", PasswordCredentials(username="u", password="p"))

        with pytest.raises(ProblemNotFoundError):
            await adapter.submit(
                "u1",
                SubmissionRequest(
                    problem=SDUTProblemRef(problem_id=9999),
                    language_id="C++",
                    code="x",
                ),
            )

        with pytest.raises(SessionExpiredError):
            await adapter.submit(
                "u1",
                SubmissionRequest(
                    problem=SDUTProblemRef(problem_id=1000),
                    language_id="C++",
                    code="x",
                ),
            )
