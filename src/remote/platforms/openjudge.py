from __future__ import annotations

import base64
import logging
import re
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from remote.base import BaseAdapter
from remote.exceptions import (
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
    OpenJudgeProblemRef,
    PasswordCredentials,
    Platform,
    ProblemRef,
    ProblemStatement,
    SampleCase,
    SessionKey,
    SessionState,
    SubmissionReceipt,
    SubmissionRequest,
    SubmissionResult,
    Verdict,
)

_OPENJUDGE_BASE = "http://bailian.openjudge.cn"

logger = logging.getLogger(__name__)

_OPENJUDGE_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="G++", name="G++"),
    LanguageOption(id="GCC", name="GCC"),
    LanguageOption(id="Java", name="Java"),
    LanguageOption(id="Python3", name="Python3"),
    LanguageOption(id="PyPy3", name="PyPy3"),
    LanguageOption(id="Pascal", name="Pascal"),
]


def _map_openjudge_verdict(raw: str) -> Verdict:
    cleaned = re.sub(r"^(?:状态|status)\s*[:：]\s*", "", raw.strip(), flags=re.IGNORECASE)
    text = cleaned.strip().lower()
    if not text or "waiting" in text or "pending" in text:
        return Verdict.PENDING
    if "compiling" in text or "running" in text or "judging" in text:
        return Verdict.JUDGING
    if text == "accepted" or "accepted" in text:
        return Verdict.AC
    if "wrong answer" in text:
        return Verdict.WA
    if "time limit exceeded" in text:
        return Verdict.TLE
    if "memory limit exceeded" in text:
        return Verdict.MLE
    if "runtime error" in text:
        return Verdict.RE
    if "compile error" in text or "compilation error" in text:
        return Verdict.CE
    if "presentation error" in text:
        return Verdict.PE
    if "output limit exceeded" in text:
        return Verdict.OLE
    if "system error" in text:
        return Verdict.SYSTEM_ERROR
    return Verdict.UNKNOWN


def _parse_metric(text: str) -> int | None:
    m = re.search(r"(\d+)", text)
    return int(m.group(1)) if m else None


def parse_openjudge_status_html(html: str, group: str = "practice") -> list[SubmissionResult]:
    soup = BeautifulSoup(html, "lxml")
    results: list[SubmissionResult] = []
    for tr in soup.select("table tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 8:
            continue
        sol_link = tr.find("a", href=re.compile(r"/solution/(\d+)/?"))
        if sol_link is None:
            continue
        m_id = re.search(r"/solution/(\d+)", str(sol_link.get("href", "")))
        if not m_id:
            continue
        run_id = m_id.group(1)

        handle = tds[0].get_text(strip=True) or None
        prob_text = tds[2].get_text(strip=True)
        m_prob = re.match(r"([A-Za-z0-9_-]+)\s*:", prob_text)
        prob_id = m_prob.group(1) if m_prob else None
        raw_verdict = tds[3].get_text(" ", strip=True)
        memory_kb = _parse_metric(tds[4].get_text(strip=True))
        time_ms = _parse_metric(tds[5].get_text(strip=True))
        language = tds[7].get_text(strip=True) or None

        problem_ref = (
            OpenJudgeProblemRef(group=group, problem_id=prob_id) if prob_id is not None else None
        )
        results.append(
            SubmissionResult(
                platform=Platform.OPENJUDGE,
                run_id=run_id,
                problem=problem_ref,
                handle=handle,
                verdict=_map_openjudge_verdict(raw_verdict),
                raw_verdict=raw_verdict,
                time_ms=time_ms,
                memory_kb=memory_kb,
                language=language,
                url=f"{_OPENJUDGE_BASE}/{group}/solution/{run_id}/",
            )
        )
    return results


def parse_openjudge_solution_html(
    html: str,
    run_id: str,
    group: str = "practice",
) -> SubmissionResult:
    soup = BeautifulSoup(html, "lxml")
    raw_verdict = ""
    result_node = soup.select_one("p.compile-status a, .compile-status, .result")
    if result_node is not None:
        raw_verdict = result_node.get_text(" ", strip=True)

    info: dict[str, str] = {}
    for dt in soup.select("dl dt"):
        dd = dt.find_next_sibling("dd")
        if dd is not None:
            info[dt.get_text(strip=True).rstrip(":：").lower()] = dd.get_text(" ", strip=True)

    if not raw_verdict:
        raw_verdict = info.get("结果") or info.get("result") or "Unknown"

    time_ms = _parse_metric(info.get("时间") or info.get("time") or "")
    memory_kb = _parse_metric(info.get("内存") or info.get("memory") or "")
    language = info.get("语言") or info.get("language")
    handle = info.get("提交人") or info.get("user")

    prob_val = info.get("题目") or info.get("problem") or ""
    m_prob = re.match(r"([A-Za-z0-9_-]+)", prob_val)
    problem_ref = (
        OpenJudgeProblemRef(group=group, problem_id=m_prob.group(1)) if m_prob else None
    )

    compile_info: str | None = None
    verdict = _map_openjudge_verdict(raw_verdict)
    if verdict == Verdict.CE:
        pre = soup.select_one("pre.compile-info, pre")
        if pre is not None:
            compile_info = pre.get_text()

    return SubmissionResult(
        platform=Platform.OPENJUDGE,
        run_id=run_id,
        problem=problem_ref,
        handle=handle,
        verdict=verdict,
        raw_verdict=raw_verdict,
        time_ms=time_ms,
        memory_kb=memory_kb,
        language=language,
        compile_info=compile_info,
        url=f"{_OPENJUDGE_BASE}/{group}/solution/{run_id}/",
    )


def _extract_openjudge_display_name(html: str) -> str | None:
    """Extract logged-in display name from OpenJudge top toolbar HTML."""
    soup = BeautifulSoup(html, "lxml")
    toolbar = soup.select_one("#userToolbar")
    if toolbar is not None:
        for a in toolbar.find_all("a", href=True):
            href = str(a.get("href") or "")
            text = a.get_text(strip=True)
            if "/user/" in href and text:
                return text
        for a in toolbar.find_all("a"):
            text = a.get_text(strip=True)
            href = str(a.get("href") or "")
            if (
                text
                and "/auth/" not in href
                and "/register/" not in href
                and "/settings/" not in href
                and text not in ("登出", "退出", "设置", "登入", "注册", "Logout", "Login")
            ):
                return text
    return None


class OpenJudgeAdapter(BaseAdapter):
    """Bailian / OpenJudge (bailian.openjudge.cn) adapter."""

    platform = Platform.OPENJUDGE
    capabilities = frozenset(
        {
            Capability.PASSWORD_LOGIN,
            Capability.COOKIE_IMPORT,
            Capability.DIRECT_SUBMIT,
            Capability.FETCH_PROBLEM,
        }
    )

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, PasswordCredentials):
            raise InvalidCredentialsError(
                "OpenJudge login requires PasswordCredentials",
                platform=self.platform,
            )

        cookies: dict[str, str] = {}
        resp = await self._http.post(
            f"{_OPENJUDGE_BASE}/api/auth/login/",
            data={
                "email": credentials.username,
                "password": credentials.password.get_secret_value(),
                "redirectUrl": "/",
            },
            headers={"X-Requested-With": "XMLHttpRequest"},
            cookies=cookies,
            follow_redirects=False,
            retry=False,
        )
        for k, v in resp.cookies.items():
            cookies[k] = v

        try:
            body: Any = resp.json()
        except Exception as exc:
            raise ParseError(
                "Invalid JSON from OpenJudge login API",
                platform=self.platform,
                detail=str(exc),
            ) from exc

        if not isinstance(body, dict) or body.get("result") != "SUCCESS":
            raise InvalidCredentialsError(
                "OpenJudge login failed",
                platform=self.platform,
                detail=str(body.get("message") if isinstance(body, dict) else body),
            )

        state = SessionState(
            key=key,
            auth_mode="password",
            handle=credentials.username,
            cookies=cookies,
            extra={"login_email": credentials.username},
        )
        # Resolve actual OpenJudge display name used by status page userName filter
        await self._do_check_session(state)
        return state

    async def _do_check_session(self, state: SessionState) -> bool:
        resp = await self._http.get(
            f"{_OPENJUDGE_BASE}/",
            cookies=state.cookies,
            headers=state.headers,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v
        html = resp.text
        logged_in = "/auth/logout/" in html or "logout" in html.lower()
        if logged_in:
            display_name = _extract_openjudge_display_name(html)
            if display_name:
                state.handle = display_name
        return logged_in

    async def _do_submit(
        self,
        state: SessionState,
        req: SubmissionRequest,
    ) -> SubmissionReceipt:
        assert isinstance(req.problem, OpenJudgeProblemRef)
        group = req.problem.group
        pid = req.problem.problem_id

        page = await self._http.get(
            f"{_OPENJUDGE_BASE}/{group}/{pid}/submit/",
            cookies=state.cookies,
            headers=state.headers,
            follow_redirects=False,
        )
        if page.status_code in (401, 403) or "/auth/login" in page.headers.get("location", ""):
            raise SessionExpiredError("OpenJudge session expired", platform=self.platform)
        if page.status_code == 404:
            raise ProblemNotFoundError(
                f"OpenJudge problem {group}/{pid} not found",
                platform=self.platform,
            )

        soup = BeautifulSoup(page.text, "lxml")
        form = soup.find("form", action=re.compile(r"submit", re.IGNORECASE))
        if form is None:
            if "/auth/login" in page.text:
                raise SessionExpiredError("OpenJudge session expired", platform=self.platform)
            raise ParseError("Could not find submit form on OpenJudge", platform=self.platform)

        action = str(form.get("action") or f"/{group}/api/solution/submitv2/")
        submit_url = action if action.startswith("http") else f"{_OPENJUDGE_BASE}{action}"

        payload: dict[str, str] = {}
        for inp in form.find_all("input"):
            name = inp.get("name")
            if name and inp.get("type") == "hidden":
                payload[str(name)] = str(inp.get("value") or "")
        payload["problemNumber"] = pid
        payload["language"] = req.language_id
        if payload.get("sourceEncode", "").lower() == "base64":
            payload["source"] = base64.b64encode(req.code.encode("utf-8")).decode("ascii")
        else:
            payload["source"] = req.code

        resp = await self._http.post(
            submit_url,
            data=payload,
            headers={**state.headers, "X-Requested-With": "XMLHttpRequest"},
            cookies=state.cookies,
            follow_redirects=False,
            retry=False,
        )
        for k, v in resp.cookies.items():
            state.cookies[k] = v

        if resp.status_code in (401, 403):
            raise SessionExpiredError("OpenJudge session expired", platform=self.platform)

        # OpenJudge returns either JSON {"result": "SUCCESS", "redirect": "..."} or 302 Location
        redirect_target = resp.headers.get("location", "")
        if not redirect_target:
            try:
                body = resp.json()
                if isinstance(body, dict):
                    if body.get("result") != "SUCCESS":
                        raise SubmissionRejectedError(
                            "OpenJudge rejected submission",
                            platform=self.platform,
                            detail=str(body.get("message") or body),
                        )
                    redirect_target = str(body.get("redirect") or "")
            except SubmissionRejectedError:
                raise
            except Exception:
                logger.debug("OpenJudge submit response was not JSON; falling back to raw body")
                redirect_target = resp.text

        m_id = re.search(r"/solution/(\d+)", redirect_target)
        if not m_id:
            raise ParseError(
                "OpenJudge submission succeeded but could not extract solution ID",
                platform=self.platform,
                detail=redirect_target[:200],
            )
        run_id = m_id.group(1)
        return SubmissionReceipt(
            platform=self.platform,
            run_id=run_id,
            problem=req.problem,
            url=f"{_OPENJUDGE_BASE}/{group}/solution/{run_id}/",
        )

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        group = problem.group if isinstance(problem, OpenJudgeProblemRef) else "practice"
        resp = await self._http.get(
            f"{_OPENJUDGE_BASE}/{group}/solution/{run_id}/",
            cookies=state.cookies,
            headers=state.headers,
            follow_redirects=False,
        )
        if resp.status_code in (401, 403) or "/auth/login" in resp.headers.get("location", ""):
            raise SessionExpiredError("OpenJudge session expired", platform=self.platform)
        return parse_openjudge_solution_html(resp.text, run_id, group=group)

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        # Resolve real display name if missing or still holding login email
        if not state.handle or "@" in state.handle:
            await self._do_check_session(state)

        group = problem.group if isinstance(problem, OpenJudgeProblemRef) else "practice"
        base_params: dict[str, str] = {}
        if isinstance(problem, OpenJudgeProblemRef):
            base_params["problemNumber"] = problem.problem_id
        if state.handle:
            base_params["userName"] = state.handle

        target_limit = max(1, limit)
        max_pages = min(50, (target_limit + 14) // 15)
        results: list[SubmissionResult] = []
        seen_ids: set[str] = set()

        for page in range(1, max_pages + 1):
            params = dict(base_params)
            if page > 1:
                params["page"] = str(page)

            resp = await self._http.get(
                f"{_OPENJUDGE_BASE}/{group}/status/",
                params=params,
                cookies=state.cookies,
                headers=state.headers,
            )
            page_rows = parse_openjudge_status_html(resp.text, group=group)
            if not page_rows:
                break

            added_on_page = 0
            for r in page_rows:
                if r.run_id in seen_ids:
                    continue
                seen_ids.add(r.run_id)
                results.append(r)
                added_on_page += 1
                if len(results) >= target_limit:
                    break

            if len(results) >= target_limit or added_on_page == 0:
                break
            # Stop if there is no next page link in the pagination bar
            if f"page={page + 1}" not in resp.text:
                break

        return results

    async def _do_list_languages(
        self,
        state: SessionState | None,
        *,
        problem: ProblemRef | None = None,
    ) -> list[LanguageOption]:
        return list(_OPENJUDGE_LANGUAGES)

    async def _do_fetch_problem(
        self,
        state: SessionState | None,
        problem: ProblemRef,
    ) -> ProblemStatement:
        assert isinstance(problem, OpenJudgeProblemRef)
        url = f"{_OPENJUDGE_BASE}/{problem.group}/{problem.problem_id}/"
        resp = await self._http.get(
            url,
            cookies=state.cookies if state else None,
            headers=state.headers if state else None,
        )
        if resp.status_code == 404:
            raise ProblemNotFoundError(
                f"OpenJudge problem {problem.group}/{problem.problem_id} not found",
                platform=self.platform,
            )
        soup = BeautifulSoup(resp.text, "lxml")
        h2 = soup.select_one(".problem-title h2, #pageTitle h2, h2")
        title = h2.get_text(strip=True) if h2 else problem.problem_id
        # Strip leading "1753:" prefix if present
        title = re.sub(r"^[A-Za-z0-9_-]+\s*[:：]\s*", "", title)

        time_limit_ms: int | None = None
        memory_limit_kb: int | None = None
        params_dl = soup.select_one("dl.problem-params")
        if params_dl:
            dts = params_dl.find_all("dt")
            dds = params_dl.find_all("dd")
            for dt, dd in zip(dts, dds, strict=False):
                label = dt.get_text(strip=True)
                val = dd.get_text(strip=True)
                if "时间" in label or "Time" in label:
                    time_limit_ms = _parse_metric(val)
                elif "内存" in label or "Memory" in label:
                    memory_limit_kb = _parse_metric(val)

        sections: dict[str, str] = {}
        content_dl = soup.select_one("dl.problem-content")
        if content_dl:
            dts = content_dl.find_all("dt", recursive=False)
            dds = content_dl.find_all("dd", recursive=False)
            for dt, dd in zip(dts, dds, strict=False):
                key = dt.get_text(strip=True).lower()
                sections[key] = dd.decode_contents()

        sample_in = ""
        sample_out = ""
        description_html = ""
        input_html = ""
        output_html = ""
        hint_html = ""
        for k, html in sections.items():
            if "描述" in k or "description" in k:
                description_html = html
            elif "样例输入" in k or "sample input" in k:
                sample_in = BeautifulSoup(html, "lxml").get_text("\n")
            elif "样例输出" in k or "sample output" in k:
                sample_out = BeautifulSoup(html, "lxml").get_text("\n")
            elif "输入" in k or "input" in k:
                input_html = html
            elif "输出" in k or "output" in k:
                output_html = html
            elif "提示" in k or "hint" in k:
                hint_html = html

        samples = (
            [SampleCase(input=sample_in, output=sample_out)] if (sample_in or sample_out) else []
        )
        return ProblemStatement(
            platform=self.platform,
            problem=problem,
            title=title,
            time_limit_ms=time_limit_ms,
            memory_limit_kb=memory_limit_kb,
            description_html=description_html,
            input_html=input_html,
            output_html=output_html,
            samples=samples,
            hint_html=hint_html,
            source_url=url,
        )
