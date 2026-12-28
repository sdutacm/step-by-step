from __future__ import annotations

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
    PasswordCredentials,
    Platform,
    ProblemRef,
    PTAProblemRef,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    Verdict,
)

_PTA_BASE = "https://pintia.cn"
_PTA_API = f"{_PTA_BASE}/api"
_PTA_PASSPORT_API = "https://passport.pintia.cn/api"
_PTA_JSON_HEADERS = {
    "Accept": "application/json;charset=UTF-8",
    "Origin": _PTA_BASE,
    "Referer": f"{_PTA_BASE}/",
}

_PTA_STATUS_MAP: dict[str, Verdict] = {
    "WAITING": Verdict.PENDING,
    "PENDING": Verdict.PENDING,
    "QUEUING": Verdict.PENDING,
    "JUDGING": Verdict.JUDGING,
    "COMPILING": Verdict.JUDGING,
    "RUNNING": Verdict.JUDGING,
    "ACCEPTED": Verdict.AC,
    "PARTIAL_ACCEPTED": Verdict.PA,
    "WRONG_ANSWER": Verdict.WA,
    "TIME_LIMIT_EXCEEDED": Verdict.TLE,
    "MEMORY_LIMIT_EXCEEDED": Verdict.MLE,
    "RUNTIME_ERROR": Verdict.RE,
    "SEGMENTATION_FAULT": Verdict.RE,
    "FLOAT_POINT_EXCEPTION": Verdict.RE,
    "NON_ZERO_EXIT_CODE": Verdict.RE,
    "COMPILE_ERROR": Verdict.CE,
    "PRESENTATION_ERROR": Verdict.PE,
    "OUTPUT_LIMIT_EXCEEDED": Verdict.OLE,
    "INTERNAL_ERROR": Verdict.SYSTEM_ERROR,
    "MULTIPLE_ERROR": Verdict.WA,
}

_PTA_DEFAULT_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="GXX", name="C++ (g++)"),
    LanguageOption(id="GCC", name="C (gcc)"),
    LanguageOption(id="CLANGXX", name="C++ (clang++)"),
    LanguageOption(id="JAVA", name="Java (javac)"),
    LanguageOption(id="PYTHON3", name="Python 3"),
    LanguageOption(id="PYPY3", name="PyPy 3"),
]


def _parse_pta_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _extract_compile_info(submission: dict[str, Any]) -> str | None:
    contents = submission.get("judgeResponseContents") or []
    for item in contents:
        if not isinstance(item, dict):
            continue
        prog = item.get("programmingJudgeResponseContent") or item
        comp = prog.get("compilationResult")
        if isinstance(comp, dict) and comp.get("log"):
            return str(comp["log"])
    return None


def parse_pta_submission(
    data: dict[str, Any],
    *,
    problem_set_id: str | None = None,
    default_handle: str | None = None,
) -> SubmissionResult:
    sub = data.get("submission") if isinstance(data.get("submission"), dict) else data
    run_id = str(sub["id"])
    raw_status = str(sub.get("status") or "WAITING")
    verdict = _PTA_STATUS_MAP.get(raw_status.upper(), Verdict.UNKNOWN)

    ps_id = problem_set_id or str(sub.get("problemSetId") or "")
    psp_id = str(sub.get("problemSetProblemId") or "")
    problem_ref = (
        PTAProblemRef(problem_set_id=ps_id, problem_set_problem_id=psp_id)
        if ps_id and psp_id
        else None
    )

    time_raw = sub.get("time")
    time_ms: int | None = None
    if time_raw is not None:
        # PTA returns seconds (float) or milliseconds depending on endpoint
        val = float(time_raw)
        is_seconds = 0 < val < 30 and isinstance(time_raw, float)
        time_ms = int(round(val * 1000)) if is_seconds else int(val)

    mem_raw = sub.get("memory")
    memory_kb: int | None = None
    if mem_raw is not None:
        mem_int = int(mem_raw)
        memory_kb = mem_int // 1024 if mem_int > 1024 * 1024 else mem_int

    score = float(sub["score"]) if sub.get("score") is not None else None
    user = sub.get("user") or {}
    handle = user.get("nickname") or user.get("email") or default_handle

    return SubmissionResult(
        platform=Platform.PTA,
        run_id=run_id,
        problem=problem_ref,
        handle=handle,
        verdict=verdict,
        raw_verdict=raw_status,
        time_ms=time_ms,
        memory_kb=memory_kb,
        score=score,
        language=sub.get("compiler"),
        compile_info=_extract_compile_info(sub),
        submitted_at=_parse_pta_datetime(sub.get("submitAt")),
        url=f"{_PTA_BASE}/problem-sets/{ps_id}/submissions/{run_id}" if ps_id else None,
        raw_payload=sub,
    )


class PTAAdapter(BaseAdapter):
    """PTA / Pintia (pintia.cn) adapter: password login first, Cookie/cURL import fallback.

    Note: PTA is currently a commercial platform where regular user accounts generally lack
    submission permissions on public/migrated problem sets (returning HTTP 403 PERMISSION_DENIED).
    Session validation and submission history queries remain functional with a valid PTASession.
    """

    platform = Platform.PTA
    capabilities = frozenset(
        {Capability.PASSWORD_LOGIN, Capability.COOKIE_IMPORT, Capability.DIRECT_SUBMIT}
    )

    def _headers(self, state: SessionState | None) -> dict[str, str]:
        hdrs = dict(_PTA_JSON_HEADERS)
        if state is not None:
            hdrs.update(state.headers)
        return hdrs

    def _check_pta_error(self, status_code: int, body: Any) -> None:
        if status_code == 401:
            raise SessionExpiredError("PTA session expired", platform=self.platform)
        if not isinstance(body, dict) or "error" not in body:
            return
        err = body.get("error") or {}
        code = str(err.get("code") or "").upper()
        msg = str(err.get("message") or "")
        combined = f"{code} {msg}".lower()
        if "not_logged_in" in combined or "unauthorized" in combined:
            raise SessionExpiredError("PTA session expired", platform=self.platform, detail=msg)
        if any(k in combined for k in ("captcha", "geetest", "slider", "verify", "challenge")):
            raise ChallengeRequiredError(
                "PTA requires interactive CAPTCHA/slider verification",
                platform=self.platform,
                detail=msg or code,
            )

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "PTA login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        resp = await self._http.post(
            f"{_PTA_PASSPORT_API}/users/sessions",
            json={
                "email": credentials.username,
                "password": credentials.password.get_secret_value(),
                "rememberMe": True,
            },
            headers=_PTA_JSON_HEADERS,
            cookies=cookies,
            retry=False,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        body: Any = None
        try:
            body = resp.json()
        except Exception:
            pass

        if resp.status_code == 406:
            raise ChallengeRequiredError(
                "PTA rejected direct password login (HTTP 406); use import_session() instead",
                platform=self.platform,
                detail="HTTP 406",
            )

        if resp.status_code >= 400:
            self._check_pta_error(resp.status_code, body)
            detail = ""
            if isinstance(body, dict) and isinstance(body.get("error"), dict):
                detail = str(body["error"].get("message") or body["error"].get("code") or "")
            raise InvalidCredentialsError(
                "PTA password login failed",
                platform=self.platform,
                detail=detail or f"HTTP {resp.status_code}",
            )

        user = (body or {}).get("user") if isinstance(body, dict) else {}
        handle = (user or {}).get("nickname") or (user or {}).get("email") or credentials.username
        return SessionState(
            key=key,
            auth_mode="password",
            handle=handle,
            cookies=cookies,
        )

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_PTA_API}/users/profile",
            cookies=state.cookies,
            headers=self._headers(state),
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v
        if resp.status_code != 200:
            return False
        try:
            body = resp.json()
        except Exception:
            return False
        if not isinstance(body, dict):
            return False

        user = body.get("user")
        if isinstance(user, dict) and user.get("id"):
            state.handle = user.get("nickname") or user.get("email") or state.handle
            state.extra["pta_user_id"] = str(user["id"])
            return True

        # Live /api/users/profile returns userAccount.account.id + studentUsers
        user_account = body.get("userAccount")
        account = user_account.get("account") if isinstance(user_account, dict) else None
        student_users = body.get("studentUsers")
        first_student = (
            student_users[0]
            if isinstance(student_users, list)
            and student_users
            and isinstance(student_users[0], dict)
            else None
        )
        uid = (
            (account.get("id") if isinstance(account, dict) else None)
            or (first_student.get("userId") if first_student else None)
        )
        if uid:
            state.extra["pta_user_id"] = str(uid)
            if first_student and first_student.get("name") and not state.handle:
                state.handle = str(first_student["name"])
            elif not state.handle:
                state.handle = str(uid)
            return True
        return False

    async def _resolve_exam_id(self, state: SessionState, problem_set_id: str) -> str:
        cache: dict[str, str] = state.extra.setdefault("pta_exam_ids", {})
        if problem_set_id in cache:
            return cache[problem_set_id]

        resp = await self._http.get(
            f"{_PTA_API}/problem-sets/{problem_set_id}/exams",
            cookies=state.cookies,
            headers=self._headers(state),
        )
        body = resp.json() if resp.content else {}
        self._check_pta_error(resp.status_code, body)
        if resp.status_code == 404:
            raise ProblemNotFoundError(
                f"PTA problem set {problem_set_id} not found",
                platform=self.platform,
            )

        exam = body.get("exam") if isinstance(body, dict) else None
        exam_id = str(exam["id"]) if isinstance(exam, dict) and exam.get("id") else None
        if not exam_id:
            raise ParseError(
                f"Could not resolve exam ID for PTA problem set {problem_set_id}",
                platform=self.platform,
            )
        cache[problem_set_id] = exam_id
        return exam_id

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, PTAProblemRef)
        exam_id = await self._resolve_exam_id(state, req.problem.problem_set_id)

        payload = {
            "problemType": "PROGRAMMING",
            "details": [
                {
                    "problemSetProblemId": req.problem.problem_set_problem_id,
                    "programmingSubmissionDetail": {
                        "program": req.code,
                        "compiler": req.language_id,
                    },
                }
            ],
        }
        resp = await self._http.post(
            f"{_PTA_API}/exams/{exam_id}/submissions",
            json=payload,
            cookies=state.cookies,
            headers=self._headers(state),
            retry=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v

        body = resp.json() if resp.content else {}
        self._check_pta_error(resp.status_code, body)
        if resp.status_code >= 400:
            err = body.get("error") if isinstance(body, dict) else None
            msg = str(err.get("message") or err.get("code")) if isinstance(err, dict) else str(body)
            raise SubmissionRejectedError(
                "PTA rejected submission",
                platform=self.platform,
                detail=msg,
            )

        sub_id = body.get("submissionId") if isinstance(body, dict) else None
        if not sub_id:
            raise ParseError(
                "PTA submit succeeded but response is missing submissionId",
                platform=self.platform,
            )
        run_id = str(sub_id)
        return SubmissionReceipt(
            platform=self.platform,
            run_id=run_id,
            problem=req.problem,
            url=f"{_PTA_BASE}/problem-sets/{req.problem.problem_set_id}/submissions/{run_id}",
        )

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        resp = await self._http.get(
            f"{_PTA_API}/submissions/{run_id}",
            cookies=state.cookies,
            headers=self._headers(state),
        )
        body = resp.json() if resp.content else {}
        self._check_pta_error(resp.status_code, body)
        if resp.status_code != 200 or not isinstance(body, dict):
            raise ParseError(f"Failed to fetch PTA submission {run_id}", platform=self.platform)

        ps_id = problem.problem_set_id if isinstance(problem, PTAProblemRef) else None
        return parse_pta_submission(body, problem_set_id=ps_id, default_handle=state.handle)

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        if not isinstance(problem, PTAProblemRef):
            raise ProblemNotFoundError(
                "PTA list_submissions requires PTAProblemRef with problem_set_id",
                platform=self.platform,
            )

        params: dict[str, Any] = {
            "limit": max(1, limit),
            "problem_set_problem_id": problem.problem_set_problem_id,
        }
        resp = await self._http.get(
            f"{_PTA_API}/problem-sets/{problem.problem_set_id}/submissions",
            params=params,
            cookies=state.cookies,
            headers=self._headers(state),
        )
        body = resp.json() if resp.content else {}
        self._check_pta_error(resp.status_code, body)
        rows = body.get("submissions") if isinstance(body, dict) else None
        if not isinstance(rows, list):
            raise ParseError("Unexpected PTA submissions list payload", platform=self.platform)

        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since
        results: list[SubmissionResult] = []
        for row in rows:
            parsed = parse_pta_submission(
                row,
                problem_set_id=problem.problem_set_id,
                default_handle=state.handle,
            )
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
        return list(_PTA_DEFAULT_LANGUAGES)
