from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup

from remote.base import BaseAdapter
from remote.exceptions import (
    InvalidCredentialsError,
    NetworkError,
    ParseError,
    SessionExpiredError,
    SubmissionRejectedError,
    UpstreamServerError,
)
from remote.models import (
    Capability,
    Credentials,
    LanguageOption,
    PasswordCredentials,
    Platform,
    ProblemRef,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    UVAProblemRef,
    Verdict,
)

_UVA_BASE = "https://onlinejudge.org"
_UHUNT_API = "https://uhunt.onlinejudge.org/api"

_UVA_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="1", name="ANSI C 5.3.0"),
    LanguageOption(id="2", name="JAVA 1.8.0"),
    LanguageOption(id="3", name="C++ 5.3.0"),
    LanguageOption(id="4", name="PASCAL 3.0.0"),
    LanguageOption(id="5", name="C++11 5.3.0"),
    LanguageOption(id="6", name="PYTH3 3.5.1"),
]

_UVA_LANG_ID_TO_NAME: dict[int, str] = {int(opt.id): opt.name for opt in _UVA_LANGUAGES}

_UHUNT_VERDICT_MAP: dict[int, tuple[Verdict, str]] = {
    10: (Verdict.SYSTEM_ERROR, "Submission error"),
    15: (Verdict.SYSTEM_ERROR, "Can't be judged"),
    20: (Verdict.PENDING, "In queue"),
    30: (Verdict.CE, "Compile error"),
    35: (Verdict.SYSTEM_ERROR, "Restricted function"),
    40: (Verdict.RE, "Runtime error"),
    45: (Verdict.OLE, "Output limit"),
    50: (Verdict.TLE, "Time limit"),
    60: (Verdict.MLE, "Memory limit"),
    70: (Verdict.WA, "Wrong answer"),
    80: (Verdict.PE, "PresentationE"),
    90: (Verdict.AC, "Accepted"),
}


def _map_uva_text_verdict(raw: str) -> Verdict:
    text = raw.strip().lower()
    if not text or "queue" in text or "sent to judge" in text:
        return Verdict.PENDING
    if "running" in text or "compiling" in text or "judging" in text:
        return Verdict.JUDGING
    if "accepted" in text:
        return Verdict.AC
    if "wrong answer" in text:
        return Verdict.WA
    if "time limit" in text:
        return Verdict.TLE
    if "memory limit" in text:
        return Verdict.MLE
    if "runtime error" in text:
        return Verdict.RE
    if "compilation error" in text or "compile error" in text:
        return Verdict.CE
    if "presentation error" in text:
        return Verdict.PE
    if "output limit" in text:
        return Verdict.OLE
    return Verdict.UNKNOWN


def parse_uhunt_submission(row: list[Any], handle: str | None) -> SubmissionResult:
    """Parse uHunt array: [sub_id, pid, verdict_id, runtime_ms, submit_ts, lang_id, rank]."""
    sub_id = str(row[0])
    pid = int(row[1])
    verdict_id = int(row[2])
    runtime_ms = int(row[3]) if row[3] is not None and int(row[3]) >= 0 else None
    submit_ts = int(row[4]) if row[4] is not None else None
    lang_id = int(row[5]) if len(row) > 5 and row[5] is not None else None

    verdict, label = _UHUNT_VERDICT_MAP.get(verdict_id, (Verdict.UNKNOWN, f"Unknown({verdict_id})"))
    submitted_at = datetime.fromtimestamp(submit_ts, tz=UTC) if submit_ts is not None else None

    return SubmissionResult(
        platform=Platform.UVA,
        run_id=sub_id,
        problem=UVAProblemRef(problem_id=pid),
        handle=handle,
        verdict=verdict,
        raw_verdict=label,
        time_ms=runtime_ms,
        language=_UVA_LANG_ID_TO_NAME.get(lang_id, str(lang_id)) if lang_id is not None else None,
        submitted_at=submitted_at,
        url=f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=9",
    )


def parse_uva_my_submissions_html(html: str, handle: str | None) -> list[SubmissionResult]:
    soup = BeautifulSoup(html, "lxml")
    results: list[SubmissionResult] = []
    for tr in soup.select("table tr.sectiontableentry1, table tr.sectiontableentry2"):
        tds = tr.find_all("td")
        if len(tds) < 7:
            continue
        run_id = tds[0].get_text(strip=True)
        if not run_id.isdigit():
            continue
        prob_num_str = tds[1].get_text(strip=True)
        prob_link = tds[2].find("a", href=re.compile(r"problem=(\d+)"))
        m_pid = re.search(r"problem=(\d+)", str(prob_link.get("href", ""))) if prob_link else None
        raw_verdict = tds[3].get_text(" ", strip=True)
        language = tds[4].get_text(strip=True) or None
        runtime_str = tds[5].get_text(strip=True)
        time_ms: int | None = None
        try:
            time_ms = int(round(float(runtime_str) * 1000))
        except ValueError:
            pass

        problem_ref = (
            UVAProblemRef(
                problem_id=int(m_pid.group(1)),
                problem_num=int(prob_num_str) if prob_num_str.isdigit() else None,
            )
            if m_pid
            else None
        )
        results.append(
            SubmissionResult(
                platform=Platform.UVA,
                run_id=run_id,
                problem=problem_ref,
                handle=handle,
                verdict=_map_uva_text_verdict(raw_verdict),
                raw_verdict=raw_verdict,
                time_ms=time_ms,
                language=language,
                url=f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=9",
            )
        )
    return results


class UVaAdapter(BaseAdapter):
    """UVa Online Judge (onlinejudge.org) adapter with uHunt API primary + HTML fallback."""

    platform = Platform.UVA
    capabilities = frozenset(
        {Capability.PASSWORD_LOGIN, Capability.COOKIE_IMPORT, Capability.DIRECT_SUBMIT}
    )

    async def _resolve_uhunt_uid(self, handle: str) -> int | None:
        try:
            resp = await self._http.get(f"{_UHUNT_API}/uname2uid/{handle}", retry=True)
            uid = int(resp.text.strip())
            return uid if uid > 0 else None
        except (NetworkError, UpstreamServerError, ValueError):
            return None

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "UVa login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        home = await self._http.get(f"{_UVA_BASE}/index.php", cookies=cookies)
        for k, v in home.cookies.items():
            cookies[k] = v

        soup = BeautifulSoup(home.text, "lxml")
        form = soup.find("form", id="mod_loginform") or soup.find(
            "form", action=re.compile(r"com_comprofiler|login", re.IGNORECASE)
        )
        if form is None:
            raise ParseError("Could not locate UVa login form", platform=self.platform)

        default_action = f"{_UVA_BASE}/index.php?option=com_comprofiler&task=login"
        action = str(form.get("action") or default_action)
        login_url = action if action.startswith("http") else f"{_UVA_BASE}/{action.lstrip('/')}"

        payload: dict[str, str] = {}
        for inp in form.find_all("input"):
            name = inp.get("name")
            if name and inp.get("type") == "hidden":
                payload[str(name)] = str(inp.get("value") or "")
        payload["username"] = credentials.username
        payload["passwd"] = credentials.password.get_secret_value()
        payload["remember"] = "yes"
        payload["Submit"] = "Login"

        resp = await self._http.post(
            login_url,
            data=payload,
            cookies=cookies,
            follow_redirects=False,
            retry=False,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        if "incorrect username or password" in resp.text.lower():
            raise InvalidCredentialsError(
                "UVa username or password is incorrect",
                platform=self.platform,
            )

        extra: dict[str, Any] = {}
        uid = await self._resolve_uhunt_uid(credentials.username)
        if uid is not None:
            extra["uva_uid"] = uid

        state = SessionState(
            key=key,
            auth_mode="password",
            handle=credentials.username,
            cookies=cookies,
            extra=extra,
        )
        if not await self._do_check_session(state):
            raise InvalidCredentialsError("UVa login verification failed", platform=self.platform)
        return state

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=9",
            cookies=state.cookies,
            headers=state.headers,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v
        lower = resp.text.lower()
        return "my submissions" in lower and "you are not authorised" not in lower

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, UVAProblemRef)
        form_data: dict[str, str] = {
            "language": req.language_id,
            "code": req.code,
        }
        if req.problem.problem_num is not None:
            form_data["localid"] = str(req.problem.problem_num)
        else:
            form_data["problemid"] = str(req.problem.problem_id)

        resp = await self._http.post(
            f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=25&page=save_submission",
            data=form_data,
            cookies=state.cookies,
            headers=state.headers,
            follow_redirects=True,
            retry=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v

        text = resp.text
        lower = text.lower()
        if "you are not authorised" in lower or "please login" in lower:
            raise SessionExpiredError(
                "UVa session expired during submission",
                platform=self.platform,
            )

        m = re.search(r"submission\s+received\s+with\s+id\s+(\d+)", text, re.IGNORECASE)
        if not m:
            if "error" in lower or "invalid" in lower:
                raise SubmissionRejectedError(
                    "UVa rejected submission",
                    platform=self.platform,
                    detail=text[:200].strip(),
                )
            raise ParseError(
                "Could not extract submission ID from UVa response",
                platform=self.platform,
            )

        run_id = m.group(1)
        return SubmissionReceipt(
            platform=self.platform,
            run_id=run_id,
            problem=req.problem,
            url=f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=9",
        )

    async def _fetch_from_uhunt(
        self,
        state: SessionState,
        *,
        limit: int = 50,
    ) -> list[SubmissionResult] | None:
        uid = state.extra.get("uva_uid")
        if uid is None and state.handle:
            uid = await self._resolve_uhunt_uid(state.handle)
            if uid is not None:
                state.extra["uva_uid"] = uid
        if uid is None:
            return None

        try:
            resp = await self._http.get(
                f"{_UHUNT_API}/subs-user-last/{uid}/{max(1, limit)}",
                retry=True,
            )
            body = resp.json()
        except (NetworkError, UpstreamServerError, ValueError):
            return None

        if not isinstance(body, dict) or not isinstance(body.get("subs"), list):
            return None

        subs = [parse_uhunt_submission(row, state.handle) for row in body["subs"]]
        subs.sort(key=lambda s: int(s.run_id), reverse=True)
        return subs

    async def _fetch_from_html(self, state: SessionState) -> list[SubmissionResult]:
        resp = await self._http.get(
            f"{_UVA_BASE}/index.php?option=com_onlinejudge&Itemid=9",
            cookies=state.cookies,
            headers=state.headers,
        )
        if "you are not authorised" in resp.text.lower():
            raise SessionExpiredError("UVa session expired", platform=self.platform)
        return parse_uva_my_submissions_html(resp.text, state.handle)

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        subs = await self._fetch_from_uhunt(state, limit=50)
        if subs is None:
            subs = await self._fetch_from_html(state)
        for sub in subs:
            if sub.run_id == str(run_id):
                return sub
        raise ParseError(f"UVa submission {run_id} not found", platform=self.platform)

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        fetch_limit = max(limit * 3, 50) if isinstance(problem, UVAProblemRef) else limit
        subs = await self._fetch_from_uhunt(state, limit=fetch_limit)
        if subs is None:
            subs = await self._fetch_from_html(state)

        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since
        results: list[SubmissionResult] = []
        for sub in subs:
            if isinstance(problem, UVAProblemRef) and isinstance(sub.problem, UVAProblemRef):
                if sub.problem.problem_id != problem.problem_id:
                    continue
            if since_utc is not None and sub.submitted_at is not None:
                sub_dt = (
                    sub.submitted_at
                    if since_utc.tzinfo
                    else sub.submitted_at.replace(tzinfo=None)
                )
                if sub_dt < since_utc:
                    continue
            results.append(sub)
            if len(results) >= limit:
                break
        return results

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        return list(_UVA_LANGUAGES)
