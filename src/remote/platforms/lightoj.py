from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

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
    LanguageOption,
    LightOJProblemRef,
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

_LIGHTOJ_BASE = "https://lightoj.com"
_LIGHTOJ_API = f"{_LIGHTOJ_BASE}/api/v1"
_LIGHTOJ_HEADERS = {"Accept": "application/json"}

logger = logging.getLogger(__name__)

_LIGHTOJ_VERDICT_MAP: dict[str, Verdict] = {
    "PENDING": Verdict.PENDING,
    "QUEUED": Verdict.PENDING,
    "IN_QUEUE": Verdict.PENDING,
    "JUDGING": Verdict.JUDGING,
    "RUNNING": Verdict.JUDGING,
    "COMPILING": Verdict.JUDGING,
    "ACCEPTED": Verdict.AC,
    "AC": Verdict.AC,
    "WRONG_ANSWER": Verdict.WA,
    "WRONG ANSWER": Verdict.WA,
    "WA": Verdict.WA,
    "TIME_LIMIT_EXCEEDED": Verdict.TLE,
    "TIME LIMIT EXCEEDED": Verdict.TLE,
    "TLE": Verdict.TLE,
    "MEMORY_LIMIT_EXCEEDED": Verdict.MLE,
    "MEMORY LIMIT EXCEEDED": Verdict.MLE,
    "MLE": Verdict.MLE,
    "RUNTIME_ERROR": Verdict.RE,
    "RUNTIME ERROR": Verdict.RE,
    "RE": Verdict.RE,
    "COMPILATION_ERROR": Verdict.CE,
    "COMPILE_ERROR": Verdict.CE,
    "COMPILATION ERROR": Verdict.CE,
    "CE": Verdict.CE,
    "PRESENTATION_ERROR": Verdict.PE,
    "OUTPUT_LIMIT_EXCEEDED": Verdict.OLE,
    "PARTIALLY_ACCEPTED": Verdict.PA,
    "SYSTEM_ERROR": Verdict.SYSTEM_ERROR,
}

_LIGHTOJ_VERDICT_ID_MAP: dict[int, tuple[Verdict, str]] = {
    1: (Verdict.AC, "Accepted"),
    2: (Verdict.WA, "Wrong Answer"),
    3: (Verdict.TLE, "Time Limit Exceeded"),
    4: (Verdict.MLE, "Memory Limit Exceeded"),
    5: (Verdict.OLE, "Output Limit Exceeded"),
    6: (Verdict.RE, "Runtime Error"),
    7: (Verdict.CE, "Compilation Error"),
    8: (Verdict.PE, "Presentation Error"),
    9: (Verdict.SYSTEM_ERROR, "System Error"),
}

_LIGHTOJ_DEFAULT_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="c", name="C"),
    LanguageOption(id="cpp17", name="C++ 17"),
    LanguageOption(id="cpp20", name="C++ 20"),
    LanguageOption(id="java", name="Java"),
    LanguageOption(id="python3", name="Python 3"),
    LanguageOption(id="pypy3", name="PyPy 3"),
]


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def parse_lightoj_submission(
    data: dict[str, Any],
    *,
    default_handle: str | None = None,
) -> SubmissionResult:
    run_id = str(data.get("submissionId") or data.get("id"))

    status_str = str(data.get("submissionStatusStr") or "").strip().lower()
    raw_verdict_str = data.get("verdictStr") or data.get("verdict")
    verdict_id = data.get("verdictId")

    if raw_verdict_str:
        raw_verdict = str(raw_verdict_str)
        verdict = _LIGHTOJ_VERDICT_MAP.get(raw_verdict.strip().upper(), Verdict.UNKNOWN)
    elif status_str and status_str != "judged":
        raw_verdict = status_str
        verdict = (
            Verdict.JUDGING
            if any(k in status_str for k in ("judg", "run", "compil"))
            else Verdict.PENDING
        )
    elif verdict_id is not None and int(verdict_id) in _LIGHTOJ_VERDICT_ID_MAP:
        verdict, raw_verdict = _LIGHTOJ_VERDICT_ID_MAP[int(verdict_id)]
    else:
        raw_verdict = str(data.get("status") or status_str or "PENDING")
        verdict = _LIGHTOJ_VERDICT_MAP.get(raw_verdict.strip().upper(), Verdict.UNKNOWN)

    prob = data.get("problem") or {}
    slug = (
        prob.get("problemHandleStr")
        or data.get("problemHandleStr")
        or data.get("problemSlug")
    )
    problem_ref = LightOJProblemRef(slug=str(slug)) if slug else None

    user = data.get("user") or {}
    handle = user.get("userHandleStr") or user.get("handle") or default_handle

    time_raw = (
        data.get("maxCpuFloat")
        if data.get("maxCpuFloat") is not None
        else data.get("executionTimeMs")
        if data.get("executionTimeMs") is not None
        else data.get("timeMs")
    )
    time_ms = int(round(float(time_raw))) if time_raw is not None else None

    mem_raw = (
        data.get("maxMemoryInt")
        if data.get("maxMemoryInt") is not None
        else data.get("memoryKb")
        if data.get("memoryKb") is not None
        else data.get("memoryUsedKb")
    )
    memory_kb = int(mem_raw) if mem_raw is not None else None

    score = float(data["score"]) if data.get("score") is not None else None

    return SubmissionResult(
        platform=Platform.LIGHTOJ,
        run_id=run_id,
        problem=problem_ref,
        handle=handle,
        verdict=verdict,
        raw_verdict=raw_verdict,
        time_ms=time_ms,
        memory_kb=memory_kb,
        score=score,
        language=data.get("progLangStr") or data.get("languageStr") or data.get("language"),
        compile_info=data.get("compileError") or data.get("compilerMessage"),
        submitted_at=_parse_iso_dt(
            data.get("created_at") or data.get("createdAt") or data.get("submittedAt")
        ),
        url=f"{_LIGHTOJ_BASE}/submission/{run_id}",
        raw_payload=data,
    )


class LightOJAdapter(BaseAdapter):
    """LightOJ (lightoj.com) adapter: password login first, Cookie/Token import fallback."""

    platform = Platform.LIGHTOJ
    capabilities = frozenset(
        {Capability.PASSWORD_LOGIN, Capability.COOKIE_IMPORT, Capability.DIRECT_SUBMIT}
    )

    def _headers(self, state: SessionState | None) -> dict[str, str]:
        hdrs = dict(_LIGHTOJ_HEADERS)
        if state is not None:
            hdrs.update(state.headers)
            token = state.extra.get("access_token")
            if token and "Authorization" not in hdrs:
                hdrs["Authorization"] = f"Bearer {token}"
        return hdrs

    def _check_error(self, status_code: int, body: Any) -> None:
        if status_code == 401:
            raise SessionExpiredError("LightOJ session expired", platform=self.platform)
        if isinstance(body, dict):
            errors = body.get("errors") or body.get("message") or ""
            text = " ".join(str(x) for x in errors) if isinstance(errors, list) else str(errors)
            lower = text.lower()
            if any(k in lower for k in ("captcha", "turnstile", "recaptcha", "verify")):
                raise ChallengeRequiredError(
                    "LightOJ requires CAPTCHA/Turnstile verification",
                    platform=self.platform,
                    detail=text,
                )

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "LightOJ login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        resp = await self._http.post(
            f"{_LIGHTOJ_API}/login",
            json={
                "email": credentials.username,
                "password": credentials.password.get_secret_value(),
            },
            headers=_LIGHTOJ_HEADERS,
            cookies=cookies,
            retry=False,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        body: Any = None
        try:
            body = resp.json()
        except Exception:
            logger.debug("LightOJ login returned non-JSON (status=%s)", resp.status_code)

        if resp.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
            self._check_error(resp.status_code, body)
            raise InvalidCredentialsError(
                "LightOJ login failed",
                platform=self.platform,
                detail=str(body.get("errors") if isinstance(body, dict) else resp.status_code),
            )

        data = body.get("data") if isinstance(body, dict) else {}
        data = data if isinstance(data, dict) else {}
        extra: dict[str, Any] = {}
        token = data.get("token") or data.get("accessToken")
        if token:
            extra["access_token"] = str(token)

        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        handle = user.get("userHandleStr") or user.get("handle") or credentials.username

        return SessionState(
            key=key,
            auth_mode="password",
            handle=handle,
            cookies=cookies,
            extra=extra,
        )

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_LIGHTOJ_API}/user",
            cookies=state.cookies,
            headers=self._headers(state),
        )
        if resp.status_code != 200:
            return False
        try:
            body = resp.json()
        except Exception:
            logger.debug("LightOJ /user returned non-JSON (status=%s)", resp.status_code)
            return False
        if not isinstance(body, dict) or body.get("success") is False:
            return False
        data = body.get("data") or body
        nested_user = data.get("user") if isinstance(data, dict) else None
        user = nested_user if isinstance(nested_user, dict) else data
        if isinstance(user, dict) and any(
            user.get(k) for k in ("userHandleStr", "handle", "id")
        ):
            state.handle = user.get("userHandleStr") or user.get("handle") or state.handle
            return True
        return False

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, LightOJProblemRef)
        headers = {
            **self._headers(state),
            "Origin": _LIGHTOJ_BASE,
            "Referer": f"{_LIGHTOJ_BASE}/problem/{req.problem.slug}",
        }
        resp = await self._http.post(
            f"{_LIGHTOJ_API}/problem/{req.problem.slug}/submission",
            json={
                "codeStr": req.code,
                "progLangStr": req.language_id,
                "submissionTypeStr": "regular",
                "customInputStr": "",
            },
            cookies=state.cookies,
            headers=headers,
            retry=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v

        body = resp.json() if resp.content else {}
        self._check_error(resp.status_code, body)
        if resp.status_code == 404:
            raise ProblemNotFoundError(
                f"LightOJ problem {req.problem.slug!r} not found",
                platform=self.platform,
            )
        if resp.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
            raise SubmissionRejectedError(
                "LightOJ rejected submission",
                platform=self.platform,
                detail=str(body.get("errors") if isinstance(body, dict) else resp.status_code),
            )

        data = body.get("data") if isinstance(body, dict) else {}
        nested_sub = data.get("submission") if isinstance(data, dict) else None
        sub = nested_sub if isinstance(nested_sub, dict) else data
        sub_id = (
            sub.get("submissionId") or sub.get("id")
            if isinstance(sub, dict)
            else None
        )
        if not sub_id:
            raise ParseError(
                "LightOJ submit succeeded but missing submissionId",
                platform=self.platform,
            )
        run_id = str(sub_id)
        return SubmissionReceipt(
            platform=self.platform,
            run_id=run_id,
            problem=req.problem,
            url=f"{_LIGHTOJ_BASE}/submission/{run_id}",
        )

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        resp = await self._http.get(
            f"{_LIGHTOJ_API}/submission/{run_id}",
            cookies=state.cookies,
            headers=self._headers(state),
        )
        body = resp.json() if resp.content else {}
        self._check_error(resp.status_code, body)
        if resp.status_code != 200 or not isinstance(body, dict):
            raise ParseError(f"Failed to fetch LightOJ submission {run_id}", platform=self.platform)

        data = body.get("data") or body
        nested_sub = data.get("submission") if isinstance(data, dict) else None
        sub = nested_sub if isinstance(nested_sub, dict) else data
        if not isinstance(sub, dict):
            raise ParseError("Unexpected LightOJ submission payload", platform=self.platform)
        return parse_lightoj_submission(sub, default_handle=state.handle)

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        if isinstance(problem, LightOJProblemRef):
            url = f"{_LIGHTOJ_API}/problem/{problem.slug}/my-submissions"
            params: dict[str, Any] = {"page": 1}
        else:
            url = f"{_LIGHTOJ_API}/submissions"
            params = {"limit": max(1, limit)}
            if state.handle:
                params["userHandleStr"] = state.handle

        resp = await self._http.get(
            url,
            params=params,
            cookies=state.cookies,
            headers=self._headers(state),
        )
        body = resp.json() if resp.content else {}
        self._check_error(resp.status_code, body)
        data = body.get("data") if isinstance(body, dict) else {}
        rows: Any = None
        if isinstance(data, dict):
            user_subs = data.get("userSubmissions")
            if isinstance(user_subs, dict) and isinstance(user_subs.get("data"), list):
                rows = user_subs["data"]
            elif isinstance(data.get("submissions"), list):
                rows = data["submissions"]
        if not isinstance(rows, list):
            raise ParseError("Unexpected LightOJ submissions list payload", platform=self.platform)

        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since
        results: list[SubmissionResult] = []
        for row in rows:
            parsed = parse_lightoj_submission(row, default_handle=state.handle)
            if since_utc is not None and parsed.submitted_at is not None:
                sub_dt = (
                    parsed.submitted_at
                    if since_utc.tzinfo
                    else parsed.submitted_at.replace(tzinfo=None)
                )
                if sub_dt < since_utc:
                    continue
            results.append(parsed)
            if len(results) >= limit:
                break
        return results

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        if isinstance(problem, LightOJProblemRef):
            resp = await self._http.get(
                f"{_LIGHTOJ_API}/problem/{problem.slug}",
                headers=self._headers(state),
                cookies=state.cookies if state else None,
            )
            if resp.status_code == 200:
                body = resp.json()
                data = (body or {}).get("data") if isinstance(body, dict) else None
                langs = data.get("languages") if isinstance(data, dict) else None
                if isinstance(langs, list) and langs:
                    return [
                        LanguageOption(
                            id=str(item.get("id") or item.get("languageId") or item.get("name")),
                            name=str(item.get("name") or item.get("languageStr")),
                        )
                        for item in langs
                        if isinstance(item, dict)
                    ]
        return list(_LIGHTOJ_DEFAULT_LANGUAGES)
