from __future__ import annotations

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import ChallengeRequiredError
from remote.models import (
    CookieCredentials,
    PasswordCredentials,
    Platform,
    PTAProblemRef,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.pta import PTAAdapter
from remote.store import InMemorySessionStore


@pytest.mark.asyncio
async def test_pta_password_login_challenge_then_cookie_fallback_and_submit() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        cookie = request.headers.get("cookie", "")
        authed = "PTASession=pta_ok" in cookie

        if path == "/api/users/sessions":
            assert request.url.host == "passport.pintia.cn"
            body = request.content.decode("utf-8")
            if "captcha_user" in body:
                return httpx2.Response(
                    400,
                    json={
                        "error": {
                            "code": "GATEWAY_WRONG_CAPTCHA",
                            "message": "Wrong Captcha",
                        }
                    },
                )
            return httpx2.Response(
                200,
                headers={"set-cookie": "PTASession=pta_ok; Path=/"},
                json={"user": {"id": "u100", "nickname": "alice"}},
            )

        if path == "/api/users/profile":
            if authed:
                return httpx2.Response(
                    200,
                    json={
                        "bindings": {},
                        "studentUsers": [{"userId": "u100", "name": "alice"}],
                        "userAccount": {"account": {"id": "u100", "type": "USER"}},
                    },
                )
            return httpx2.Response(401, json={"error": {"code": "USER_NOT_LOGGED_IN"}})

        if path == "/api/problem-sets/91827364500/exams":
            return httpx2.Response(200, json={"exam": {"id": "exam_42"}})

        if path == "/api/exams/exam_42/submissions":
            return httpx2.Response(200, json={"submissionId": "sub_9001"})

        if path == "/api/submissions/sub_9001":
            return httpx2.Response(
                200,
                json={
                    "submission": {
                        "id": "sub_9001",
                        "problemSetId": "91827364500",
                        "problemSetProblemId": "91827368613",
                        "status": "PARTIAL_ACCEPTED",
                        "score": 15.0,
                        "time": 0.024,
                        "memory": 4096,
                        "compiler": "GXX",
                        "submitAt": "2026-12-28T02:00:00Z",
                    }
                },
            )

        if path == "/api/problem-sets/91827364500/submissions":
            return httpx2.Response(
                200,
                json={
                    "submissions": [
                        {
                            "id": "sub_9001",
                            "problemSetId": "91827364500",
                            "problemSetProblemId": "91827368613",
                            "status": "COMPILE_ERROR",
                            "compiler": "GXX",
                            "judgeResponseContents": [
                                {
                                    "programmingJudgeResponseContent": {
                                        "compilationResult": {"log": "undefined reference"}
                                    }
                                }
                            ],
                        }
                    ]
                },
            )

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)
    prob = PTAProblemRef(problem_set_id="91827364500", problem_set_problem_id="91827368613")

    async with PTAAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        # Password login triggers slider -> ChallengeRequiredError
        with pytest.raises(ChallengeRequiredError):
            await adapter.login("u1", PasswordCredentials(username="captcha_user", password="pw"))

        # Fallback: Cookie/cURL import works cleanly
        state = await adapter.import_session(
            "u1",
            CookieCredentials(raw_curl="curl 'https://pintia.cn' -b 'PTASession=pta_ok'"),
        )
        assert state.handle == "alice"

        # Direct password login also works when no slider is triggered
        state2 = await adapter.login("u2", PasswordCredentials(username="alice", password="pw"))
        assert state2.cookies["PTASession"] == "pta_ok"

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(problem=prob, language_id="GXX", code="int main() {}"),
        )
        assert receipt.run_id == "sub_9001"

        detail = await adapter.get_submission("u1", "sub_9001", problem=prob)
        assert detail.platform == Platform.PTA
        assert detail.verdict == Verdict.PA
        assert detail.score == 15.0
        assert detail.time_ms == 24

        subs = await adapter.list_submissions("u1", problem=prob)
        assert len(subs) == 1
        assert subs[0].verdict == Verdict.CE
        assert subs[0].compile_info == "undefined reference"
