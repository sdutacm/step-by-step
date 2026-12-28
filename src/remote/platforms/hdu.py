from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx2
from bs4 import BeautifulSoup

from remote.base import BaseAdapter
from remote.exceptions import (
    ChallengeRequiredError,
    InvalidCredentialsError,
    ParseError,
    ProblemNotFoundError,
    SessionExpiredError,
    SubmissionRejectedError,
)
from remote.models import (
    Capability,
    Credentials,
    HDUProblemRef,
    LanguageOption,
    PasswordCredentials,
    Platform,
    ProblemRef,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    Verdict,
)

_HDU_BASE = "https://acm.hdu.edu.cn"
_CST = timezone(timedelta(hours=8))

_HDU_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="0", name="G++"),
    LanguageOption(id="1", name="GCC"),
    LanguageOption(id="2", name="C++"),
    LanguageOption(id="3", name="C"),
    LanguageOption(id="4", name="Pascal"),
    LanguageOption(id="5", name="Java"),
    LanguageOption(id="6", name="C#"),
]


def _decode_hdu(resp: httpx2.Response) -> str:
    content_type = resp.headers.get("content-type", "").lower()
    if "utf-8" in content_type or "utf8" in content_type:
        return resp.content.decode("utf-8", errors="replace")
    return resp.content.decode("gb18030", errors="replace")


def _map_hdu_verdict(raw: str) -> Verdict:
    text = raw.strip().lower()
    if not text or "queuing" in text or "waiting" in text:
        return Verdict.PENDING
    if "compiling" in text or "running" in text or "judging" in text:
        return Verdict.JUDGING
    if text == "accepted":
        return Verdict.AC
    if "wrong answer" in text:
        return Verdict.WA
    if "time limit exceeded" in text:
        return Verdict.TLE
    if "memory limit exceeded" in text:
        return Verdict.MLE
    if "runtime error" in text:
        return Verdict.RE
    if "compilation error" in text:
        return Verdict.CE
    if "presentation error" in text:
        return Verdict.PE
    if "output limit exceeded" in text:
        return Verdict.OLE
    if "system error" in text:
        return Verdict.SYSTEM_ERROR
    return Verdict.UNKNOWN


def _parse_int_metric(text: str) -> int | None:
    m = re.search(r"(\d+)", text)
    return int(m.group(1)) if m else None


def _parse_hdu_time(text: str) -> datetime | None:
    try:
        dt = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=_CST).astimezone(UTC)
    except ValueError:
        return None


def parse_hdu_status_html(html: str) -> list[SubmissionResult]:
    soup = BeautifulSoup(html, "lxml")
    results: list[SubmissionResult] = []
    for tr in soup.select("table.table_text tr"):
        tds = tr.find_all("td")
        if len(tds) < 9:
            continue
        run_id_str = tds[0].get_text(strip=True)
        if not run_id_str.isdigit():
            continue
        submit_time = _parse_hdu_time(tds[1].get_text(strip=True))
        raw_verdict = tds[2].get_text(" ", strip=True)
        pid_str = tds[3].get_text(strip=True)
        time_ms = _parse_int_metric(tds[4].get_text(strip=True))
        memory_kb = _parse_int_metric(tds[5].get_text(strip=True))
        language = tds[7].get_text(strip=True) or None
        author = tds[8].get_text(strip=True) or None

        problem_ref = HDUProblemRef(pid=int(pid_str)) if pid_str.isdigit() else None
        results.append(
            SubmissionResult(
                platform=Platform.HDU,
                run_id=run_id_str,
                problem=problem_ref,
                handle=author,
                verdict=_map_hdu_verdict(raw_verdict),
                raw_verdict=raw_verdict,
                time_ms=time_ms,
                memory_kb=memory_kb,
                language=language,
                submitted_at=submit_time,
                url=f"{_HDU_BASE}/status.php?first={run_id_str}",
            )
        )
    return results


class HDUAdapter(BaseAdapter):
    """HDU Online Judge (acm.hdu.edu.cn) adapter.

    Note: HDU has experienced long-standing system issues where authenticated sessions are
    redirected to /verify.php and cannot complete user verification. When this occurs, the
    adapter raises ChallengeRequiredError.
    """

    platform = Platform.HDU
    capabilities = frozenset(
        {Capability.PASSWORD_LOGIN, Capability.COOKIE_IMPORT, Capability.DIRECT_SUBMIT}
    )

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "HDU login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        seed = await self._http.get(f"{_HDU_BASE}/", cookies=cookies)
        for k, v in seed.cookies.items():
            cookies[k] = v

        resp = await self._http.post(
            f"{_HDU_BASE}/userloginex.php?action=login",
            data={
                "username": credentials.username,
                "userpass": credentials.password.get_secret_value(),
                "login": "Sign In",
            },
            cookies=cookies,
            follow_redirects=False,
            retry=False,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        location = resp.headers.get("location", "").lower()
        if "verify.php" in location:
            raise ChallengeRequiredError(
                "HDU requires verification at /verify.php",
                platform=self.platform,
            )

        body = _decode_hdu(resp)
        if "no such user" in body.lower() or "wrong password" in body.lower():
            raise InvalidCredentialsError(
                "HDU username or password is incorrect",
                platform=self.platform,
            )

        state = SessionState(
            key=key,
            auth_mode="password",
            handle=credentials.username,
            cookies=cookies,
        )
        if not await self._do_check_session(state):
            raise InvalidCredentialsError("HDU login verification failed", platform=self.platform)
        return state

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_HDU_BASE}/",
            cookies=state.cookies,
            headers=state.headers,
            follow_redirects=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v
        if "verify.php" in resp.headers.get("location", "").lower():
            raise ChallengeRequiredError(
                "HDU requires verification at /verify.php",
                platform=self.platform,
            )
        html = _decode_hdu(resp)
        if "action=logout" in html.lower() or "sign out" in html.lower():
            m = re.search(r"userstatus\.php\?user=([^\"'&<>]+)", html, re.IGNORECASE)
            if m and not state.handle:
                state.handle = m.group(1)
            return True
        # Also probe submit.php in case / did not redirect to /verify.php directly
        probe = await self._http.get(
            f"{_HDU_BASE}/submit.php",
            cookies=state.cookies,
            headers=state.headers,
            follow_redirects=False,
        )
        if "verify.php" in probe.headers.get("location", "").lower():
            raise ChallengeRequiredError(
                "HDU requires verification at /verify.php",
                platform=self.platform,
            )
        return False

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, HDUProblemRef)
        if not state.handle:
            await self._do_check_session(state)

        prev_rows = await self._do_list_submissions(state, problem=req.problem, limit=5)
        prev_max_id = max((int(r.run_id) for r in prev_rows), default=0)

        encoded_form = urlencode(
            {
                "check": "0",
                "problemid": str(req.problem.pid),
                "language": req.language_id,
                "usercode": req.code,
            },
            encoding="gb18030",
            errors="replace",
        )
        headers = dict(state.headers)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        resp = await self._http.post(
            f"{_HDU_BASE}/submit.php?action=submit",
            content=encoded_form.encode("ascii"),
            cookies=state.cookies,
            headers=headers,
            follow_redirects=False,
            retry=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v

        location = resp.headers.get("location", "").lower()
        body = _decode_hdu(resp)
        lower_body = body.lower()

        if "verify.php" in location:
            raise ChallengeRequiredError(
                "HDU requires verification at /verify.php",
                platform=self.platform,
            )
        if "userloginex.php" in location or "please login" in lower_body or "sign in" in lower_body:
            raise SessionExpiredError(
                "HDU session expired during submission",
                platform=self.platform,
            )
        if "no such problem" in lower_body:
            raise ProblemNotFoundError(
                f"HDU problem {req.problem.pid} not found",
                platform=self.platform,
            )
        if "one or more following error" in lower_body or "code length is improper" in lower_body:
            raise SubmissionRejectedError(
                "HDU rejected submission",
                platform=self.platform,
                detail=body[:200].strip(),
            )

        # Locate the newly created run_id on status.php
        for attempt in range(3):
            rows = await self._do_list_submissions(state, problem=req.problem, limit=5)
            for row in rows:
                if int(row.run_id) > prev_max_id:
                    return SubmissionReceipt(
                        platform=self.platform,
                        run_id=row.run_id,
                        problem=req.problem,
                        submitted_at=row.submitted_at or state.updated_at,
                        url=f"{_HDU_BASE}/status.php?first={row.run_id}",
                    )
            if attempt < 2:
                await asyncio.sleep(0.5)

        raise ParseError(
            "HDU submission accepted but could not locate new run_id on status.php",
            platform=self.platform,
        )

    async def _fetch_compile_info(self, state: SessionState, run_id: str) -> str | None:
        resp = await self._http.get(
            f"{_HDU_BASE}/viewerror.php",
            params={"rid": run_id},
            cookies=state.cookies,
            headers=state.headers,
        )
        soup = BeautifulSoup(_decode_hdu(resp), "lxml")
        pre = soup.find("pre")
        return pre.get_text() if pre else None

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        params: dict[str, str] = {"first": str(run_id)}
        if state.handle:
            params["user"] = state.handle
        resp = await self._http.get(
            f"{_HDU_BASE}/status.php",
            params=params,
            cookies=state.cookies,
            headers=state.headers,
        )
        rows = parse_hdu_status_html(_decode_hdu(resp))
        for row in rows:
            if row.run_id == str(run_id):
                if row.verdict == Verdict.CE:
                    row.compile_info = await self._fetch_compile_info(state, row.run_id)
                return row
        raise ParseError(f"HDU submission {run_id} not found", platform=self.platform)

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        params: dict[str, str] = {}
        if state.handle:
            params["user"] = state.handle
        if isinstance(problem, HDUProblemRef):
            params["pid"] = str(problem.pid)

        resp = await self._http.get(
            f"{_HDU_BASE}/status.php",
            params=params,
            cookies=state.cookies,
            headers=state.headers,
        )
        rows = parse_hdu_status_html(_decode_hdu(resp))
        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since
        filtered: list[SubmissionResult] = []
        for row in rows:
            if since_utc is not None and row.submitted_at is not None:
                sub_dt = (
                    row.submitted_at
                    if since_utc.tzinfo
                    else row.submitted_at.replace(tzinfo=None)
                )
                if sub_dt < since_utc:
                    continue
            filtered.append(row)
            if len(filtered) >= limit:
                break
        return filtered

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        return list(_HDU_LANGUAGES)
