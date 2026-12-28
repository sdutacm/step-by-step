from __future__ import annotations

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import InvalidCredentialsError
from remote.models import (
    HDUProblemRef,
    PasswordCredentials,
    Platform,
    SubmissionRequest,
    Verdict,
)
from remote.platforms.hdu import HDUAdapter, parse_hdu_status_html
from remote.store import InMemorySessionStore

_HDU_STATUS_BEFORE = """
<html><body>
<table class="table_text">
<tr><td>Run ID</td><td>Submit Time</td><td>Judge Status</td><td>Pro.ID</td>
<td>Exe.Time</td><td>Exe.Memory</td><td>Code Len.</td><td>Language</td><td>Author</td></tr>
<tr><td>41081680</td><td>2026-12-19 13:20:00</td><td>Accepted</td><td>2089</td>
<td>15MS</td><td>1776K</td><td>900B</td><td>G++</td><td>alice</td></tr>
</table>
</body></html>
"""

_HDU_STATUS_AFTER = """
<html><body>
<table class="table_text">
<tr><td>Run ID</td><td>Submit Time</td><td>Judge Status</td><td>Pro.ID</td>
<td>Exe.Time</td><td>Exe.Memory</td><td>Code Len.</td><td>Language</td><td>Author</td></tr>
<tr><td>41081699</td><td>2026-12-19 13:25:10</td><td>Compilation Error</td><td>2089</td>
<td>0MS</td><td>0K</td><td>120B</td><td>G++</td><td>alice</td></tr>
<tr><td>41081680</td><td>2026-12-19 13:20:00</td><td>Accepted</td><td>2089</td>
<td>15MS</td><td>1776K</td><td>900B</td><td>G++</td><td>alice</td></tr>
</table>
</body></html>
"""


def test_parse_hdu_status_html() -> None:
    rows = parse_hdu_status_html(_HDU_STATUS_AFTER)
    assert len(rows) == 2
    assert rows[0].run_id == "41081699"
    assert rows[0].verdict == Verdict.CE
    assert rows[1].run_id == "41081680"
    assert rows[1].verdict == Verdict.AC
    assert rows[1].time_ms == 15
    assert rows[1].memory_kb == 1776


@pytest.mark.asyncio
async def test_hdu_login_submit_run_id_resolution_and_ce_info() -> None:
    submitted = False

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal submitted
        path = request.url.path

        if path == "/userloginex.php":
            body = request.content.decode("utf-8", errors="ignore")
            if "userpass=good" in body:
                return httpx2.Response(
                    302,
                    headers={"set-cookie": "PHPSESSID=hdu_sid; Path=/", "location": "/"},
                )
            return httpx2.Response(200, content="Wrong password".encode("gb18030"))

        if path == "/":
            if "PHPSESSID=hdu_sid" in request.headers.get("cookie", ""):
                html = (
                    '<a href="userstatus.php?user=alice">alice</a> '
                    '<a href="?action=logout">Sign Out</a>'
                )
                return httpx2.Response(200, content=html.encode("gb18030"))
            return httpx2.Response(200, content=b"Sign In")

        if path == "/submit.php":
            submitted = True
            return httpx2.Response(302, headers={"location": "/status.php"})

        if path == "/status.php":
            html = _HDU_STATUS_AFTER if submitted else _HDU_STATUS_BEFORE
            return httpx2.Response(200, content=html.encode("gb18030"))

        if path == "/viewerror.php":
            return httpx2.Response(
                200,
                content="<pre>main.cpp:1: error: syntax error</pre>".encode("gb18030"),
            )

        return httpx2.Response(404)

    store = InMemorySessionStore()
    cfg = PlatformConfig(min_interval_sec=0.0)
    async with HDUAdapter(
        store=store,
        config=cfg,
        transport=httpx2.MockTransport(handler),
    ) as adapter:
        with pytest.raises(InvalidCredentialsError):
            await adapter.login("u1", PasswordCredentials(username="alice", password="bad"))

        state = await adapter.login("u1", PasswordCredentials(username="alice", password="good"))
        assert state.cookies["PHPSESSID"] == "hdu_sid"

        receipt = await adapter.submit(
            "u1",
            SubmissionRequest(
                problem=HDUProblemRef(pid=2089),
                language_id="0",
                code="int main() {}",
            ),
        )
        assert receipt.run_id == "41081699"

        detail = await adapter.get_submission("u1", "41081699")
        assert detail.platform == Platform.HDU
        assert detail.verdict == Verdict.CE
        assert detail.compile_info == "main.cpp:1: error: syntax error"
