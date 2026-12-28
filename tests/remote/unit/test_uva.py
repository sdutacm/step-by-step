from __future__ import annotations

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.models import (
    PasswordCredentials,
    Platform,
    SubmissionRequest,
    UVAProblemRef,
    Verdict,
)
from remote.platforms.uva import UVaAdapter, parse_uhunt_submission
from remote.store import InMemorySessionStore

_UVA_HOME_HTML = """
<form id="mod_loginform" action="/index.php?option=com_comprofiler&task=login" method="post">
  <input type="hidden" name="op2" value="login" />
  <input type="hidden" name="abc123token" value="1" />
  <input type="text" name="username" />
  <input type="password" name="passwd" />
</form>
"""

_UVA_MY_SUBS_HTML = """
<table>
  <tr class="sectiontableentry1">
    <td>30001234</td>
    <td>100</td>
    <td><a href="index.php?option=com_onlinejudge&page=show_problem&problem=36">3n+1</a></td>
    <td>Accepted</td>
    <td>C++11 5.3.0</td>
    <td>0.010</td>
    <td>2026-12-28 00:00:00</td>
  </tr>
</table>
"""


def test_parse_uhunt_submission() -> None:
    sub = parse_uhunt_submission([30001234, 36, 90, 10, 1735300000, 5, -1], "alice")
    assert sub.run_id == "30001234"
    assert isinstance(sub.problem, UVAProblemRef)
    assert sub.problem.problem_id == 36
    assert sub.verdict == Verdict.AC
    assert sub.time_ms == 10
    assert sub.language == "C++11 5.3.0"


@pytest.mark.asyncio
async def test_uva_login_submit_uhunt_and_fallback_to_html() -> None:
    uhunt_down = False

    def handler(request: httpx2.Request) -> httpx2.Response:
        host = request.url.host
        if host == "uhunt.onlinejudge.org":
            if uhunt_down:
                return httpx2.Response(502, text="Bad Gateway")
            if "/uname2uid/" in request.url.path:
                return httpx2.Response(200, text="339")
            if "/subs-user-last/" in request.url.path:
                return httpx2.Response(
                    200,
                    json={"name": "alice", "subs": [[30001234, 36, 90, 10, 1735300000, 5, -1]]},
                )
            return httpx2.Response(404)

        if request.url.path == "/index.php":
            raw_q = request.url.query
            query = raw_q.decode("utf-8") if isinstance(raw_q, bytes) else str(raw_q)
            if "task=login" in query:
                return httpx2.Response(
                    200,
                    headers={"set-cookie": "uva_sid=ok; Path=/"},
                    text="Welcome alice! My Submissions",
                )
            if "page=save_submission" in query:
                return httpx2.Response(200, text="Submission received with ID 30001234")
            if "Itemid=9" in query:
                return httpx2.Response(200, text=f"<h1>My Submissions</h1>{_UVA_MY_SUBS_HTML}")
            return httpx2.Response(200, text=_UVA_HOME_HTML)

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0, max_retries=0)
    async with UVaAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        state = await adapter.login("u1", PasswordCredentials(username="alice", password="pw"))
        assert state.extra["uva_uid"] == 339

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(
                problem=UVAProblemRef(problem_id=36, problem_num=100),
                language_id="5",
                code="int main() {}",
            ),
        )
        assert receipt.run_id == "30001234"

        # Primary: uHunt API
        res1 = await adapter.get_submission("u1", "30001234")
        assert res1.platform == Platform.UVA
        assert res1.verdict == Verdict.AC
        assert res1.time_ms == 10

        # Fallback: uHunt returns 502 -> seamlessly falls back to onlinejudge.org HTML
        uhunt_down = True
        res2 = await adapter.get_submission("u1", "30001234")
        assert res2.verdict == Verdict.AC
        assert res2.time_ms == 10
