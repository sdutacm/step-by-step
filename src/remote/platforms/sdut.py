from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from remote.base import BaseAdapter
from remote.exceptions import (
    InvalidCredentialsError,
    InvalidLanguageError,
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
    ProblemStatement,
    SampleCase,
    SDUTProblemRef,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    Verdict,
)

_SDUT_BASE = "https://oj.sdutacm.cn/onlinejudge3"
_SDUT_API = f"{_SDUT_BASE}/api"

logger = logging.getLogger(__name__)

# Verified against SDUT OnlineJudge3 ESolutionResult enum
_SDUT_RESULT_MAP: dict[int, tuple[Verdict, str]] = {
    -100: (Verdict.PENDING, "Frozen"),
    -2: (Verdict.UNKNOWN, "Cancelled"),
    -1: (Verdict.PENDING, "Rejudge Pending"),
    0: (Verdict.PENDING, "Waiting"),
    1: (Verdict.AC, "Accepted"),
    2: (Verdict.TLE, "Time Limit Exceeded"),
    3: (Verdict.MLE, "Memory Limit Exceeded"),
    4: (Verdict.WA, "Wrong Answer"),
    5: (Verdict.RE, "Runtime Error"),
    6: (Verdict.OLE, "Output Limit Exceeded"),
    7: (Verdict.CE, "Compile Error"),
    8: (Verdict.PE, "Presentation Error"),
    11: (Verdict.SYSTEM_ERROR, "System Error"),
    12: (Verdict.JUDGING, "Judging"),
    13: (Verdict.SYSTEM_ERROR, "NLF"),
}


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _parse_sdut_solution(data: dict[str, Any]) -> SubmissionResult:
    sol_id = str(data["solutionId"])
    result_code = data.get("result")
    verdict, label = _SDUT_RESULT_MAP.get(
        int(result_code) if result_code is not None else -999,
        (Verdict.UNKNOWN, f"Unknown({result_code})"),
    )

    prob = data.get("problem") or {}
    prob_id = prob.get("problemId") or data.get("problemId")
    problem_ref = SDUTProblemRef(problem_id=int(prob_id)) if prob_id is not None else None

    user = data.get("user") or {}
    handle = user.get("username")

    return SubmissionResult(
        platform=Platform.SDUT,
        run_id=sol_id,
        problem=problem_ref,
        handle=handle,
        verdict=verdict,
        raw_verdict=label,
        time_ms=int(data["time"]) if data.get("time") is not None else None,
        memory_kb=int(data["memory"]) if data.get("memory") is not None else None,
        language=data.get("language"),
        compile_info=data.get("compileInfo"),
        submitted_at=_parse_iso_datetime(data.get("createdAt")),
        url=f"{_SDUT_BASE}/solutions/{sol_id}",
        raw_payload=data,
    )


class SDUTAdapter(BaseAdapter):
    """SDUT OnlineJudge3 (oj.sdutacm.cn/onlinejudge3) adapter."""

    platform = Platform.SDUT
    capabilities = frozenset(
        {
            Capability.PASSWORD_LOGIN,
            Capability.COOKIE_IMPORT,
            Capability.DIRECT_SUBMIT,
            Capability.FETCH_PROBLEM,
        }
    )

    async def _ensure_csrf(self, cookies: dict[str, str]) -> str:
        token = cookies.get("csrfToken")
        if token:
            return token
        resp = await self._http.get(f"{_SDUT_API}/getSession", cookies=cookies)
        for k, v in resp.cookies.items():
            cookies[k] = v
        token = cookies.get("csrfToken", "")
        if not token:
            raise ParseError("Failed to obtain csrfToken from SDUT OJ", platform=self.platform)
        return token

    async def _api_post(
        self,
        endpoint: str,
        payload: dict[str, Any],
        *,
        cookies: dict[str, str],
        headers: dict[str, str] | None = None,
        retry: bool | None = None,
    ) -> dict[str, Any]:
        csrf = await self._ensure_csrf(cookies)
        req_headers = dict(headers or {})
        req_headers["x-csrf-token"] = csrf
        resp = await self._http.post(
            f"{_SDUT_API}/{endpoint}",
            json=payload,
            cookies=cookies,
            headers=req_headers,
            retry=retry,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        if resp.status_code == 401:
            raise SessionExpiredError("SDUT OJ session expired", platform=self.platform)

        try:
            body = resp.json()
        except Exception as exc:
            raise ParseError(
                f"Invalid JSON from SDUT API {endpoint}",
                platform=self.platform,
                detail=str(exc),
            ) from exc

        if not isinstance(body, dict):
            raise ParseError(
                f"Unexpected response from SDUT API {endpoint}",
                platform=self.platform,
            )
        return body

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "SDUT OJ login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        body = await self._api_post(
            "login",
            {
                "loginName": credentials.username,
                "password": credentials.password.get_secret_value(),
            },
            cookies=cookies,
            retry=False,
        )
        if not body.get("success"):
            raise InvalidCredentialsError(
                "SDUT OJ login failed",
                platform=self.platform,
                detail=str(body.get("msg") or body.get("code")),
            )

        data = body.get("data") or {}
        extra: dict[str, Any] = {}
        if data.get("userId") is not None:
            extra["sdut_user_id"] = int(data["userId"])
        if data.get("nickname"):
            extra["nickname"] = str(data["nickname"])
        if data.get("avatar"):
            extra["avatar"] = str(data["avatar"])

        return SessionState(
            key=key,
            auth_mode="password",
            handle=data.get("username") or credentials.username,
            cookies=cookies,
            extra=extra,
        )

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_SDUT_API}/getSession",
            cookies=state.cookies,
            headers=state.headers,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v
        try:
            body = resp.json()
        except Exception:
            logger.debug("SDUT getSession returned non-JSON (status=%s)", resp.status_code)
            return False
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, dict) and data.get("userId") is not None:
            state.handle = data.get("username") or state.handle
            state.extra["sdut_user_id"] = int(data["userId"])
            if data.get("nickname"):
                state.extra["nickname"] = str(data["nickname"])
            if data.get("avatar"):
                state.extra["avatar"] = str(data["avatar"])
            return True
        return False

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, SDUTProblemRef)
        body = await self._api_post(
            "submitSolution",
            {
                "problemId": req.problem.problem_id,
                "language": req.language_id,
                "code": req.code,
            },
            cookies=state.cookies,
            headers=state.headers,
            retry=False,
        )
        if not body.get("success"):
            msg = str(body.get("msg") or "")
            lower = msg.lower()
            code = body.get("code")
            if code in (1, 1001) or "login" in lower or "auth" in lower or "permission" in lower:
                raise SessionExpiredError(
                    "SDUT OJ session expired during submission",
                    platform=self.platform,
                    detail=msg,
                )
            if "problem" in lower and "not" in lower:
                raise ProblemNotFoundError(
                    f"SDUT problem {req.problem.problem_id} not found",
                    platform=self.platform,
                    detail=msg,
                )
            if "language" in lower:
                raise InvalidLanguageError(
                    f"Unsupported SDUT language {req.language_id!r}",
                    platform=self.platform,
                    detail=msg,
                )
            raise SubmissionRejectedError(
                "SDUT OJ rejected submission",
                platform=self.platform,
                detail=msg or str(code),
            )

        data = body.get("data") or {}
        sol_id = data.get("solutionId")
        if sol_id is None:
            raise ParseError(
                "SDUT submitSolution succeeded but missing solutionId",
                platform=self.platform,
            )
        run_id = str(sol_id)
        return SubmissionReceipt(
            platform=self.platform,
            run_id=run_id,
            problem=req.problem,
            url=f"{_SDUT_BASE}/solutions/{run_id}",
        )

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        body = await self._api_post(
            "getSolutionDetail",
            {"solutionId": int(run_id)},
            cookies=state.cookies,
            headers=state.headers,
            retry=True,
        )
        if not body.get("success") or not isinstance(body.get("data"), dict):
            msg = str(body.get("msg") or "")
            if "login" in msg.lower():
                raise SessionExpiredError("SDUT OJ session expired", platform=self.platform)
            raise ParseError(
                f"Failed to fetch SDUT solution {run_id}",
                platform=self.platform,
                detail=msg,
            )
        return _parse_sdut_solution(body["data"])

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since
        results: list[SubmissionResult] = []
        target_limit = max(1, limit)
        cursor_lt: int | None = None
        seen_ids: set[str] = set()

        while len(results) < target_limit:
            page_size = min(200, target_limit - len(results))
            payload: dict[str, Any] = {"limit": page_size}
            if state.extra.get("sdut_user_id") is not None:
                payload["userId"] = int(state.extra["sdut_user_id"])
            elif state.handle:
                payload["username"] = state.handle
            if isinstance(problem, SDUTProblemRef):
                payload["problemId"] = problem.problem_id
            if cursor_lt is not None:
                payload["lt"] = cursor_lt

            body = await self._api_post(
                "getSolutionList",
                payload,
                cookies=state.cookies,
                headers=state.headers,
                retry=True,
            )
            if not body.get("success") or not isinstance(body.get("data"), dict):
                raise ParseError(
                    "Failed to fetch SDUT solution list",
                    platform=self.platform,
                    detail=str(body.get("msg") or ""),
                )

            rows = body["data"].get("rows") or []
            if not rows:
                break

            reached_since = False
            last_sol_id: int | None = None
            for row in rows:
                parsed = _parse_sdut_solution(row)
                try:
                    last_sol_id = int(parsed.run_id)
                except ValueError:
                    pass
                if parsed.run_id in seen_ids:
                    continue
                seen_ids.add(parsed.run_id)

                if since_utc is not None and parsed.submitted_at is not None:
                    sub_dt = (
                        parsed.submitted_at
                        if since_utc.tzinfo
                        else parsed.submitted_at.replace(tzinfo=None)
                    )
                    if sub_dt < since_utc:
                        reached_since = True
                        break
                results.append(parsed)
                if len(results) >= target_limit:
                    break

            if reached_since or len(rows) < page_size or last_sol_id is None:
                break
            if cursor_lt is not None and last_sol_id >= cursor_lt:
                break
            cursor_lt = last_sol_id

        return results

    async def login_crawler(self, username: str, password: str) -> dict[str, str]:
        """Log in with a dedicated crawler account and return session cookies."""
        cookies: dict[str, str] = {}
        body = await self._api_post(
            "login",
            {"loginName": username, "password": password},
            cookies=cookies,
            retry=False,
        )
        if not body.get("success"):
            raise InvalidCredentialsError(
                "SDUT OJ crawler login failed",
                platform=self.platform,
                detail=str(body.get("msg") or body.get("code")),
            )
        return cookies

    async def list_global_submissions(
        self,
        *,
        cookies: dict[str, str],
        stop_at_id: int | None = None,
        limit: int = 2000,
        overlap: int = 50,
    ) -> list[SubmissionResult]:
        """Fetch global SDUTOJ submission feed without user filter, paginated by `lt`."""
        results: list[SubmissionResult] = []
        target_limit = max(1, limit)
        cursor_lt: int | None = None
        seen_ids: set[str] = set()
        stop_threshold = (
            max(0, stop_at_id - max(0, overlap)) if stop_at_id is not None else None
        )

        while len(results) < target_limit:
            page_size = min(200, target_limit - len(results))
            payload: dict[str, Any] = {"limit": page_size}
            if cursor_lt is not None:
                payload["lt"] = cursor_lt

            body = await self._api_post(
                "getSolutionList",
                payload,
                cookies=cookies,
                retry=True,
            )
            if not body.get("success") or not isinstance(body.get("data"), dict):
                msg = str(body.get("msg") or "")
                if "login" in msg.lower():
                    raise SessionExpiredError(
                        "SDUT OJ crawler session expired", platform=self.platform
                    )
                raise ParseError(
                    "Failed to fetch global SDUT solution list",
                    platform=self.platform,
                    detail=msg,
                )

            rows = body["data"].get("rows") or []
            if not rows:
                break

            reached_stop = False
            last_sol_id: int | None = None
            for row in rows:
                parsed = _parse_sdut_solution(row)
                try:
                    sol_int = int(parsed.run_id)
                    last_sol_id = sol_int
                except ValueError:
                    sol_int = None

                if parsed.run_id in seen_ids:
                    continue
                seen_ids.add(parsed.run_id)

                if stop_threshold is not None and sol_int is not None and sol_int <= stop_threshold:
                    reached_stop = True
                    break

                results.append(parsed)
                if len(results) >= target_limit:
                    break

            if reached_stop or len(rows) < page_size or last_sol_id is None:
                break
            if cursor_lt is not None and last_sol_id >= cursor_lt:
                break
            cursor_lt = last_sol_id

        return results

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        cookies = dict(state.cookies) if state is not None else {}
        body = await self._api_post("getLanguageConfig", {}, cookies=cookies, retry=True)
        if not body.get("success") or not isinstance(body.get("data"), list):
            raise ParseError(
                "Failed to fetch SDUT language config",
                platform=self.platform,
                detail=str(body.get("msg") or ""),
            )
        return [
            LanguageOption(
                id=str(item["language"]),
                name=str(item["language"]),
                compiler=item.get("version"),
            )
            for item in body["data"]
            if item.get("language")
        ]

    async def _do_fetch_problem(
        self,
        state: SessionState | None,
        problem: ProblemRef,
    ) -> ProblemStatement:
        assert isinstance(problem, SDUTProblemRef)
        cookies = dict(state.cookies) if state is not None else {}
        body = await self._api_post(
            "getProblemDetail",
            {"problemId": problem.problem_id},
            cookies=cookies,
            retry=True,
        )
        if not body.get("success") or not isinstance(body.get("data"), dict):
            raise ProblemNotFoundError(
                f"SDUT problem {problem.problem_id} not found",
                platform=self.platform,
                detail=str(body.get("msg") or ""),
            )
        data = body["data"]
        samples: list[SampleCase] = []
        raw_samples = data.get("samples")
        if isinstance(raw_samples, list):
            for s in raw_samples:
                if isinstance(s, dict):
                    samples.append(
                        SampleCase(
                            input=str(s.get("in") or s.get("input") or ""),
                            output=str(s.get("out") or s.get("output") or ""),
                        )
                    )
        return ProblemStatement(
            platform=self.platform,
            problem=problem,
            title=str(data.get("title") or problem.problem_id),
            time_limit_ms=int(data["timeLimit"]) if data.get("timeLimit") is not None else None,
            memory_limit_kb=(
                int(data["memoryLimit"]) if data.get("memoryLimit") is not None else None
            ),
            description_html=str(data.get("description") or ""),
            input_html=str(data.get("input") or ""),
            output_html=str(data.get("output") or ""),
            samples=samples,
            hint_html=str(data.get("hint") or ""),
            source_url=f"{_SDUT_BASE}/problems/{problem.problem_id}",
        )
