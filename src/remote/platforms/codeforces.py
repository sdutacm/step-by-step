from __future__ import annotations

import hashlib
import re
import secrets
import string
import time
from datetime import UTC, datetime
from typing import Any

import httpx2
from bs4 import BeautifulSoup

from remote.base import BaseAdapter
from remote.config import PlatformConfig
from remote.crypto import CredentialCipher
from remote.exceptions import (
    ConfigurationError,
    InvalidCredentialsError,
    ParseError,
    RateLimitedError,
    SessionExpiredError,
    UpstreamServerError,
)
from remote.models import (
    Capability,
    CodeforcesApiCredentials,
    CodeforcesProblemRef,
    Credentials,
    LanguageOption,
    Platform,
    ProblemRef,
    ProblemStatement,
    SampleCase,
    SessionKey,
    SessionState,
    SubmissionResult,
    Verdict,
)
from remote.store import CredentialProvider, SessionStore

_CF_API_BASE = "https://codeforces.com/api"
_RAND_ALPHABET = string.ascii_lowercase + string.digits

_CF_VERDICT_MAP: dict[str, Verdict] = {
    "OK": Verdict.AC,
    "WRONG_ANSWER": Verdict.WA,
    "TIME_LIMIT_EXCEEDED": Verdict.TLE,
    "IDLENESS_LIMIT_EXCEEDED": Verdict.TLE,
    "MEMORY_LIMIT_EXCEEDED": Verdict.MLE,
    "RUNTIME_ERROR": Verdict.RE,
    "COMPILATION_ERROR": Verdict.CE,
    "PRESENTATION_ERROR": Verdict.PE,
    "PARTIAL": Verdict.PA,
    "TESTING": Verdict.JUDGING,
    "CHALLENGED": Verdict.WA,
    "SKIPPED": Verdict.UNKNOWN,
    "REJECTED": Verdict.SYSTEM_ERROR,
    "FAILED": Verdict.SYSTEM_ERROR,
    "CRASHED": Verdict.SYSTEM_ERROR,
    "INPUT_PREPARATION_CRASHED": Verdict.SYSTEM_ERROR,
    "SECURITY_VIOLATED": Verdict.SYSTEM_ERROR,
}

# Static reference list (Codeforces is TRACK_ONLY and does not submit via SDK).
_CF_LANGUAGES: list[LanguageOption] = [
    LanguageOption(id="89", name="GNU G++23 14.2 (64 bit, msys2)"),
    LanguageOption(id="91", name="GNU G++20 13.2 (64 bit, winlibs)"),
    LanguageOption(id="54", name="GNU G++17 7.3.0"),
    LanguageOption(id="43", name="GNU GCC C11 5.1.0"),
    LanguageOption(id="31", name="Python 3.8.10"),
    LanguageOption(id="70", name="PyPy 3.10 (7.3.15, 64bit)"),
    LanguageOption(id="87", name="Java 21 64bit"),
    LanguageOption(id="75", name="Rust 1.75.0 (2021)"),
]


def sign_cf_params(
    method_name: str,
    params: dict[str, Any],
    api_key: str,
    api_secret: str,
    *,
    rand: str | None = None,
    timestamp: int | None = None,
) -> dict[str, str]:
    """Build signed Codeforces API query parameters per official CF API spec.

    apiSig = <6-char rand> + sha512(<rand>/<method>?<sorted_k=v>#<apiSecret>)
    """
    prefix = rand if rand is not None else "".join(secrets.choice(_RAND_ALPHABET) for _ in range(6))
    ts = timestamp if timestamp is not None else int(time.time())

    signed: dict[str, str] = {str(k): str(v) for k, v in params.items() if v is not None}
    signed["apiKey"] = api_key
    signed["time"] = str(ts)

    sorted_items = sorted(signed.items(), key=lambda kv: (kv[0], kv[1]))
    query = "&".join(f"{k}={v}" for k, v in sorted_items)
    payload = f"{prefix}/{method_name}?{query}#{api_secret}"
    digest = hashlib.sha512(payload.encode("utf-8")).hexdigest()
    signed["apiSig"] = f"{prefix}{digest}"
    return signed


def _submission_url(contest_id: int | None, run_id: int) -> str | None:
    if contest_id is None:
        return None
    kind = "gym" if contest_id >= 100000 else "contest"
    return f"https://codeforces.com/{kind}/{contest_id}/submission/{run_id}"


def _parse_cf_submission(item: dict[str, Any], default_handle: str | None) -> SubmissionResult:
    raw_verdict = item.get("verdict") or "TESTING"
    verdict = _CF_VERDICT_MAP.get(raw_verdict, Verdict.UNKNOWN)

    prob = item.get("problem") or {}
    contest_id = item.get("contestId") or prob.get("contestId")
    index = prob.get("index")
    problem_ref = (
        CodeforcesProblemRef(contest_id=int(contest_id), index=str(index))
        if contest_id is not None and index is not None
        else None
    )

    run_id = int(item["id"])
    created_ts = item.get("creationTimeSeconds")
    submitted_at = (
        datetime.fromtimestamp(int(created_ts), tz=UTC) if created_ts is not None else None
    )

    author = item.get("author") or {}
    members = author.get("members") or []
    handle = members[0].get("handle") if members else default_handle

    mem_bytes = item.get("memoryConsumedBytes")
    memory_kb = int(mem_bytes) // 1024 if mem_bytes is not None else None
    raw_time = item.get("timeConsumedMillis")
    time_ms = int(raw_time) if raw_time is not None else None

    return SubmissionResult(
        platform=Platform.CODEFORCES,
        run_id=str(run_id),
        problem=problem_ref,
        handle=handle,
        verdict=verdict,
        raw_verdict=raw_verdict,
        time_ms=time_ms,
        memory_kb=memory_kb,
        score=float(item["points"]) if item.get("points") is not None else None,
        language=item.get("programmingLanguage"),
        submitted_at=submitted_at,
        url=_submission_url(int(contest_id) if contest_id is not None else None, run_id),
        raw_payload=item,
    )


class CodeforcesAdapter(BaseAdapter):
    """Codeforces / Gym TRACK_ONLY adapter using mandatory signed API requests."""

    platform = Platform.CODEFORCES
    capabilities = frozenset({Capability.TRACK_ONLY, Capability.FETCH_PROBLEM})

    def __init__(
        self,
        *,
        store: SessionStore,
        config: PlatformConfig | None = None,
        cipher: CredentialCipher | None = None,
        credential_provider: CredentialProvider | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        effective_config = config or PlatformConfig(min_interval_sec=2.1)
        super().__init__(
            store=store,
            config=effective_config,
            cipher=cipher,
            credential_provider=credential_provider,
            transport=transport,
        )

    def _decrypt_cf_credentials(self, state: SessionState) -> CodeforcesApiCredentials:
        if self._cipher is None:
            raise ConfigurationError(
                "CodeforcesAdapter requires CredentialCipher to decrypt api_key/api_secret",
                platform=self.platform,
            )
        if not state.encrypted_credentials:
            raise SessionExpiredError(
                "Codeforces session is missing encrypted API credentials",
                platform=self.platform,
            )
        creds = self._cipher.decrypt_credentials(state.encrypted_credentials)
        if not isinstance(creds, CodeforcesApiCredentials):
            raise InvalidCredentialsError(
                "Stored credentials are not CodeforcesApiCredentials",
                platform=self.platform,
            )
        return creds

    async def _call_cf_api(
        self,
        method_name: str,
        params: dict[str, Any],
        creds: CodeforcesApiCredentials,
    ) -> Any:
        signed_params = sign_cf_params(
            method_name,
            params,
            creds.api_key.get_secret_value(),
            creds.api_secret.get_secret_value(),
        )
        resp = await self._http.get(f"{_CF_API_BASE}/{method_name}", params=signed_params)
        try:
            body = resp.json()
        except Exception as exc:
            raise ParseError(
                f"Invalid JSON from Codeforces API {method_name}",
                platform=self.platform,
                detail=str(exc),
            ) from exc

        if not isinstance(body, dict):
            raise ParseError(
                f"Unexpected response structure from Codeforces API {method_name}",
                platform=self.platform,
            )

        if body.get("status") != "OK":
            comment = str(body.get("comment") or "Unknown Codeforces API error")
            lower = comment.lower()
            if "call limit exceeded" in lower:
                raise RateLimitedError(
                    "Codeforces API call limit exceeded",
                    platform=self.platform,
                    detail=comment,
                )
            auth_markers = ("apikey", "apisig", "authorization", "not found", "invalid")
            if any(k in lower for k in auth_markers):
                raise InvalidCredentialsError(
                    "Codeforces API authentication or handle validation failed",
                    platform=self.platform,
                    detail=comment,
                )
            if resp.status_code >= 500:
                raise UpstreamServerError(
                    "Codeforces API error",
                    platform=self.platform,
                    detail=comment,
                    status_code=resp.status_code,
                )
            raise ParseError(
                f"Codeforces API {method_name} failed",
                platform=self.platform,
                detail=comment,
            )

        return body.get("result")

    async def _do_login(self, key: SessionKey, credentials: Credentials) -> SessionState:
        if not isinstance(credentials, CodeforcesApiCredentials):
            raise InvalidCredentialsError(
                "Codeforces requires CodeforcesApiCredentials (handle, api_key, api_secret)",
                platform=self.platform,
            )
        if self._cipher is None:
            raise ConfigurationError(
                "CodeforcesAdapter requires CredentialCipher to persist api_key/api_secret",
                platform=self.platform,
            )

        # Verify handle + api_key + api_secret with a minimal signed request
        await self._call_cf_api(
            "user.status",
            {"handle": credentials.handle, "from": 1, "count": 1},
            credentials,
        )
        encrypted = self._cipher.encrypt_credentials(credentials)
        return SessionState(
            key=key,
            auth_mode="cf_api",
            handle=credentials.handle,
            encrypted_credentials=encrypted,
        )

    async def _do_check_session(self, state: SessionState) -> bool:
        try:
            creds = self._decrypt_cf_credentials(state)
            await self._call_cf_api(
                "user.status",
                {"handle": creds.handle, "from": 1, "count": 1},
                creds,
            )
            return True
        except (InvalidCredentialsError, SessionExpiredError):
            return False

    async def _do_get_submission(
        self,
        state: SessionState,
        run_id: str,
        *,
        problem: ProblemRef | None = None,
    ) -> SubmissionResult:
        creds = self._decrypt_cf_credentials(state)
        target_id = str(run_id)

        if isinstance(problem, CodeforcesProblemRef):
            rows = await self._call_cf_api(
                "contest.status",
                {"contestId": problem.contest_id, "handle": creds.handle},
                creds,
            )
            for item in rows or []:
                if str(item.get("id")) == target_id:
                    return _parse_cf_submission(item, creds.handle)
            raise ParseError(
                f"Submission {run_id} not found in contest {problem.contest_id}",
                platform=self.platform,
            )

        # Fallback: scan user.status pages
        rows = await self._call_cf_api(
            "user.status",
            {"handle": creds.handle, "from": 1, "count": 100},
            creds,
        )
        for item in rows or []:
            if str(item.get("id")) == target_id:
                return _parse_cf_submission(item, creds.handle)
        raise ParseError(
            f"Submission {run_id} not found in recent user.status",
            platform=self.platform,
        )

    async def _do_list_submissions(
        self,
        state: SessionState,
        *,
        problem: ProblemRef | None = None,
        since: datetime | None = None,
        limit: int = 20,
    ) -> list[SubmissionResult]:
        creds = self._decrypt_cf_credentials(state)
        since_utc = since.astimezone(UTC) if since is not None and since.tzinfo else since

        if isinstance(problem, CodeforcesProblemRef):
            rows = await self._call_cf_api(
                "contest.status",
                {"contestId": problem.contest_id, "handle": creds.handle},
                creds,
            )
            results: list[SubmissionResult] = []
            for item in rows or []:
                parsed = _parse_cf_submission(item, creds.handle)
                if (
                    isinstance(parsed.problem, CodeforcesProblemRef)
                    and parsed.problem.index.upper() != problem.index.upper()
                ):
                    continue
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

        rows = await self._call_cf_api(
            "user.status",
            {"handle": creds.handle, "from": 1, "count": max(1, limit)},
            creds,
        )
        results = []
        for item in rows or []:
            parsed = _parse_cf_submission(item, creds.handle)
            if since_utc is not None and parsed.submitted_at is not None:
                sub_dt = (
                    parsed.submitted_at
                    if since_utc.tzinfo
                    else parsed.submitted_at.replace(tzinfo=None)
                )
                if sub_dt < since_utc:
                    break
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
        return list(_CF_LANGUAGES)

    async def get_user_rating_profile(self, user_id: str) -> dict[str, Any]:
        """Fetch current rank/rating (user.info) and contest history (user.rating)."""

        async def _op(state: SessionState) -> dict[str, Any]:
            creds = self._decrypt_cf_credentials(state)
            info_rows = await self._call_cf_api("user.info", {"handles": creds.handle}, creds)
            info = info_rows[0] if isinstance(info_rows, list) and info_rows else {}
            rating_rows = await self._call_cf_api("user.rating", {"handle": creds.handle}, creds)
            history = rating_rows if isinstance(rating_rows, list) else []
            return {
                "handle": info.get("handle") or creds.handle,
                "rating": info.get("rating"),
                "max_rating": info.get("maxRating"),
                "rank": info.get("rank"),
                "max_rank": info.get("maxRank"),
                "history": history,
            }

        return await self._run_with_session(user_id, _op)

    async def _do_fetch_problem(
        self,
        state: SessionState | None,
        problem: ProblemRef,
    ) -> ProblemStatement:
        assert isinstance(problem, CodeforcesProblemRef)
        if problem.contest_id >= 100000:
            url = f"https://codeforces.com/gym/{problem.contest_id}/problem/{problem.index}"
        else:
            url = (
                f"https://codeforces.com/problemset/problem/{problem.contest_id}/{problem.index}"
            )
        resp = await self._http.get(
            url,
            cookies=state.cookies if state else None,
            headers=state.headers if state else None,
        )
        soup = BeautifulSoup(resp.text, "lxml")
        stmt = soup.select_one("div.problem-statement")
        if stmt is None:
            prob_code = f"{problem.contest_id}{problem.index}"
            raise ParseError(
                f"Could not parse Codeforces problem statement for {prob_code}",
                platform=self.platform,
            )

        title_el = stmt.select_one(".header .title")
        fallback_title = f"{problem.contest_id}{problem.index}"
        title = title_el.get_text(strip=True) if title_el else fallback_title
        title = re.sub(r"^[A-Za-z0-9]+\.\s*", "", title)

        time_limit_ms: int | None = None
        tl_el = stmt.select_one(".header .time-limit")
        if tl_el:
            m_tl = re.search(r"([\d.]+)\s*second", tl_el.get_text(" ", strip=True), re.IGNORECASE)
            if m_tl:
                time_limit_ms = int(float(m_tl.group(1)) * 1000)

        memory_limit_kb: int | None = None
        ml_el = stmt.select_one(".header .memory-limit")
        if ml_el:
            m_ml = re.search(r"(\d+)\s*megabyte", ml_el.get_text(" ", strip=True), re.IGNORECASE)
            if m_ml:
                memory_limit_kb = int(m_ml.group(1)) * 1024

        # Description is the direct child div after .header without a known class
        description_parts: list[str] = []
        input_html = ""
        output_html = ""
        hint_html = ""
        for child in stmt.find_all("div", recursive=False):
            classes = set(child.get("class") or [])
            if "header" in classes or "sample-tests" in classes:
                continue
            if "input-specification" in classes:
                for sec_title in child.select(".section-title"):
                    sec_title.decompose()
                input_html = child.decode_contents()
            elif "output-specification" in classes:
                for sec_title in child.select(".section-title"):
                    sec_title.decompose()
                output_html = child.decode_contents()
            elif "note" in classes:
                for sec_title in child.select(".section-title"):
                    sec_title.decompose()
                hint_html = child.decode_contents()
            else:
                description_parts.append(child.decode_contents())

        samples: list[SampleCase] = []
        inputs = stmt.select(".sample-tests .input pre")
        outputs = stmt.select(".sample-tests .output pre")
        for inp, out in zip(inputs, outputs, strict=False):
            samples.append(
                SampleCase(
                    input=inp.get_text("\n").strip(),
                    output=out.get_text("\n").strip(),
                )
            )

        return ProblemStatement(
            platform=self.platform,
            problem=problem,
            title=title,
            time_limit_ms=time_limit_ms,
            memory_limit_kb=memory_limit_kb,
            description_html="\n".join(description_parts),
            input_html=input_html,
            output_html=output_html,
            samples=samples,
            hint_html=hint_html,
            source_url=url,
        )
