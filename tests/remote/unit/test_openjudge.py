from __future__ import annotations

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import InvalidCredentialsError, SessionExpiredError
from remote.models import (
    OpenJudgeProblemRef,
    PasswordCredentials,
    Platform,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.openjudge import (
    OpenJudgeAdapter,
    parse_openjudge_solution_html,
    parse_openjudge_status_html,
)
from remote.store import InMemorySessionStore

_STATUS_HTML = """
<table><tbody>
<tr>
  <td>alice</td><td></td>
  <td><a href="/practice/2080/">2080: Calendar</a></td>
  <td><a href="/practice/solution/54275285/">Accepted</a></td>
  <td>53780kB</td><td>288ms</td><td>723 B</td><td>PyPy3</td><td>1分钟前</td>
</tr>
</tbody></table>
"""

_SOLUTION_HTML = """
<html><body>
  <p class="compile-status">状态: <a href="#">Accepted</a></p>
  <dl>
    <dt>题目</dt><dd>2080: Calendar</dd>
    <dt>提交人</dt><dd>alice</dd>
    <dt>内存</dt><dd>53780kB</dd>
    <dt>时间</dt><dd>288ms</dd>
    <dt>语言</dt><dd>PyPy3</dd>
  </dl>
</body></html>
"""

_SUBMIT_FORM_HTML = """
<form action="/api/solution/submitv2/" method="post">
  <input type="hidden" name="contestId" value="3" />
  <input type="hidden" name="problemNumber" value="2080" />
  <input type="hidden" name="sourceEncode" value="base64" />
  <textarea name="source"></textarea>
</form>
"""


def test_parse_openjudge_status_and_solution_html() -> None:
    rows = parse_openjudge_status_html(_STATUS_HTML)
    assert len(rows) == 1
    assert rows[0].run_id == "54275285"
    assert rows[0].verdict == Verdict.AC
    assert rows[0].time_ms == 288
    assert rows[0].memory_kb == 53780
    assert isinstance(rows[0].problem, OpenJudgeProblemRef)
    assert rows[0].problem.problem_id == "2080"

    sol = parse_openjudge_solution_html(_SOLUTION_HTML, "54275285")
    assert sol.verdict == Verdict.AC
    assert sol.language == "PyPy3"
    assert sol.handle == "alice"


@pytest.mark.asyncio
async def test_openjudge_login_submit_and_401_session_expired() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        authed = "PHPSESSID=oj_sid" in request.headers.get("cookie", "")

        if path == "/api/auth/login/":
            body = request.content.decode("utf-8")
            if "password=good" in body:
                return httpx2.Response(
                    200,
                    headers={"set-cookie": "PHPSESSID=oj_sid; Path=/"},
                    json={"result": "SUCCESS"},
                )
            return httpx2.Response(200, json={"result": "ERROR", "message": "Wrong password"})

        if path == "/":
            return httpx2.Response(200, text='<a href="/auth/logout/">Logout</a>' if authed else "")

        if path == "/practice/2080/submit/":
            if not authed:
                return httpx2.Response(401)
            return httpx2.Response(200, text=_SUBMIT_FORM_HTML)

        if path == "/api/solution/submitv2/":
            body = request.content.decode("utf-8")
            assert "sourceEncode=base64" in body
            assert "source=cHJpbnQoMSk%3D" in body
            return httpx2.Response(
                200,
                json={"result": "SUCCESS", "redirect": "/practice/solution/54275285/"},
            )

        if path == "/practice/solution/54275285/":
            if not authed:
                return httpx2.Response(401)
            return httpx2.Response(200, text=_SOLUTION_HTML)

        if path == "/practice/status/":
            return httpx2.Response(200, text=_STATUS_HTML)

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)
    async with OpenJudgeAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        with pytest.raises(InvalidCredentialsError):
            await adapter.login("u1", PasswordCredentials(username="alice", password="bad"))

        state = await adapter.login("u1", PasswordCredentials(username="alice", password="good"))
        assert state.cookies["PHPSESSID"] == "oj_sid"
        assert await adapter.check_session("u1") is True

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(
                problem=OpenJudgeProblemRef(problem_id="2080"),
                language_id="PyPy3",
                code="print(1)",
            ),
        )
        assert receipt.run_id == "54275285"

        detail = await adapter.get_submission("u1", "54275285")
        assert detail.platform == Platform.OPENJUDGE
        assert detail.verdict == Verdict.AC

        # Invalidate cookie -> 401 maps to SessionExpiredError
        state.cookies["PHPSESSID"] = "expired"
        await store.save(state)
        with pytest.raises(SessionExpiredError):
            await adapter.get_submission("u1", "54275285")
