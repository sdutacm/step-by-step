from __future__ import annotations

import asyncio
import logging
import random
import shlex
import time
from contextlib import asynccontextmanager
from http.cookiejar import CookieJar
from typing import Any, Self

import httpx2

from remote.config import PlatformConfig
from remote.exceptions import (
    ChallengeRequiredError,
    NetworkError,
    RateLimitedError,
    UpstreamServerError,
)
from remote.models import Platform

_DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/136.0.0.0 Safari/537.36"
)

_IGNORED_CURL_HEADERS = frozenset({"host", "content-length", "accept-encoding", "connection"})

_CHALLENGE_MARKERS = (
    "just a moment",
    "attention required",
    "请稍候",
    "cf-turnstile",
    "g-recaptcha",
)

_IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

logger = logging.getLogger(__name__)


def _parse_cookie_string(raw: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for item in raw.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            k = k.strip()
            if k:
                cookies[k] = v.strip()
    return cookies


def parse_curl(curl_cmd: str) -> tuple[dict[str, str], dict[str, str]]:
    """Extract (cookies, headers) from a browser 'Copy as cURL' command."""
    normalized = curl_cmd.replace("\\\r\n", " ").replace("\\\n", " ")
    try:
        tokens = shlex.split(normalized)
    except ValueError:
        tokens = normalized.split()

    cookies: dict[str, str] = {}
    headers: dict[str, str] = {}

    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token in ("-b", "--cookie") and i + 1 < len(tokens):
            cookies.update(_parse_cookie_string(tokens[i + 1]))
            i += 2
        elif token in ("-H", "--header") and i + 1 < len(tokens):
            name, sep, value = tokens[i + 1].partition(":")
            if sep:
                name = name.strip()
                value = value.strip()
                lower_name = name.lower()
                if lower_name == "cookie":
                    cookies.update(_parse_cookie_string(value))
                elif lower_name not in _IGNORED_CURL_HEADERS:
                    headers[name] = value
            i += 2
        else:
            i += 1

    return cookies, headers


def is_challenge_response(response: httpx2.Response) -> bool:
    if response.status_code not in (403, 503):
        return False
    snippet = response.text[:4096].lower()
    return any(marker in snippet for marker in _CHALLENGE_MARKERS)


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        delay = float(value.strip())
        return delay if delay >= 0 else None
    except ValueError:
        return None


class PlatformRateLimiter:
    """Concurrency semaphore + minimum interval throttle per platform."""

    def __init__(self, max_concurrency: int = 2, min_interval_sec: float = 0.5) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._min_interval_sec = min_interval_sec
        self._interval_lock = asyncio.Lock()
        self._last_started_at: float = 0.0

    @asynccontextmanager
    async def acquire(self):
        async with self._semaphore:
            if self._min_interval_sec > 0:
                async with self._interval_lock:
                    now = time.monotonic()
                    elapsed = now - self._last_started_at
                    wait_for = self._min_interval_sec - elapsed
                    if self._last_started_at > 0 and wait_for > 0:
                        await asyncio.sleep(wait_for)
                    self._last_started_at = time.monotonic()
            yield


class _NullCookieJar(CookieJar):
    """Prevents httpx2.AsyncClient from persisting cookies across users/requests."""

    def extract_cookies(self, response: Any, request: Any) -> None:
        return None


def _format_cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items())


class AsyncHttpClient:
    """httpx2.AsyncClient wrapper with per-platform proxy, rate limiting, and safe retries."""

    def __init__(
        self,
        platform: Platform,
        config: PlatformConfig | None = None,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self.platform = platform
        self.config = config or PlatformConfig()
        self._limiter = PlatformRateLimiter(
            max_concurrency=self.config.max_concurrency,
            min_interval_sec=self.config.min_interval_sec,
        )
        default_headers = {"User-Agent": self.config.user_agent or _DEFAULT_USER_AGENT}
        self._client = httpx2.AsyncClient(
            proxy=self.config.proxy,
            timeout=self.config.timeout,
            headers=default_headers,
            cookies=_NullCookieJar(),
            transport=transport,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    def _compute_backoff(self, attempt: int, retry_after: float | None = None) -> float:
        if retry_after is not None:
            return min(retry_after, self.config.retry_max_delay)
        base = self.config.retry_base_delay * (2**attempt)
        jitter = random.uniform(0, min(0.25, base * 0.25)) if base > 0 else 0.0
        return min(base + jitter, self.config.retry_max_delay)

    async def request(
        self,
        method: str,
        url: str,
        *,
        cookies: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        data: Any = None,
        json: Any = None,
        follow_redirects: bool = True,
        retry: bool | None = None,
        raise_on_challenge: bool = True,
        **kwargs: Any,
    ) -> httpx2.Response:
        upper_method = method.upper()
        allow_retry = (upper_method in _IDEMPOTENT_METHODS) if retry is None else retry
        max_attempts = (self.config.max_retries + 1) if allow_retry else 1

        req_headers = dict(headers) if headers else {}
        if cookies:
            cookie_str = _format_cookie_header(cookies)
            existing = next((k for k in req_headers if k.lower() == "cookie"), None)
            if existing is not None:
                req_headers[existing] = f"{req_headers[existing]}; {cookie_str}"
            else:
                req_headers["Cookie"] = cookie_str

        last_error: Exception | None = None
        for attempt in range(max_attempts):
            started = time.perf_counter()
            try:
                async with self._limiter.acquire():
                    response = await self._client.request(
                        upper_method,
                        url,
                        headers=req_headers or None,
                        params=params,
                        data=data,
                        json=json,
                        follow_redirects=follow_redirects,
                        **kwargs,
                    )
            except (httpx2.TimeoutException, httpx2.TransportError) as exc:
                last_error = NetworkError(
                    f"HTTP {upper_method} failed",
                    platform=self.platform,
                    detail=str(exc),
                )
                if attempt + 1 < max_attempts:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "HTTP %s %s attempt %d/%d failed (%s); retrying in %.2fs",
                        upper_method,
                        url,
                        attempt + 1,
                        max_attempts,
                        exc,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error from exc

            # URL only (params/cookies/headers never logged); CF passes signed params separately.
            logger.debug(
                "HTTP %s %s -> %s in %.0fms (attempt %d/%d)",
                upper_method,
                url,
                response.status_code,
                (time.perf_counter() - started) * 1000,
                attempt + 1,
                max_attempts,
            )

            if raise_on_challenge and is_challenge_response(response):
                logger.warning(
                    "HTTP %s %s -> %s anti-bot challenge detected",
                    upper_method,
                    url,
                    response.status_code,
                )
                raise ChallengeRequiredError(
                    "Upstream returned an anti-bot or CAPTCHA challenge",
                    platform=self.platform,
                    detail=f"HTTP {response.status_code}",
                )

            if response.status_code == 429:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                last_error = RateLimitedError(
                    platform=self.platform,
                    detail="HTTP 429",
                    retry_after=retry_after,
                )
                if attempt + 1 < max_attempts:
                    delay = self._compute_backoff(attempt, retry_after)
                    logger.warning(
                        "HTTP %s %s -> 429 rate limited (Retry-After=%s); retrying in %.2fs",
                        upper_method,
                        url,
                        retry_after,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            if response.status_code >= 500:
                last_error = UpstreamServerError(
                    platform=self.platform,
                    detail=f"HTTP {response.status_code}",
                    status_code=response.status_code,
                )
                if attempt + 1 < max_attempts:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "HTTP %s %s -> %s upstream error; retrying in %.2fs",
                        upper_method,
                        url,
                        response.status_code,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            return response

        assert last_error is not None
        raise last_error

    async def get(self, url: str, **kwargs: Any) -> httpx2.Response:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx2.Response:
        return await self.request("POST", url, **kwargs)
