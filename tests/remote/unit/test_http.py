from __future__ import annotations

import asyncio
import time

import httpx2
import pytest

from remote.config import PlatformConfig
from remote.exceptions import (
    ChallengeRequiredError,
    NetworkError,
    RateLimitedError,
    UpstreamServerError,
)
from remote.http import AsyncHttpClient, PlatformRateLimiter, parse_curl
from remote.models import Platform


def test_parse_curl_extracts_cookies_and_headers() -> None:
    cmd = """curl 'https://lightoj.com/api/v1/user' \\
      -H 'accept: application/json' \\
      -H 'host: lightoj.com' \\
      -H 'x-csrf-token: tok123' \\
      -H 'cookie: a=1; b=2' \\
      -b 'lightoj-session=xyz=9; theme=dark'"""

    cookies, headers = parse_curl(cmd)
    assert cookies == {"a": "1", "b": "2", "lightoj-session": "xyz=9", "theme": "dark"}
    assert headers["accept"] == "application/json"
    assert headers["x-csrf-token"] == "tok123"
    assert "host" not in {k.lower() for k in headers}
    assert "cookie" not in {k.lower() for k in headers}


@pytest.mark.asyncio
async def test_rate_limiter_enforces_min_interval() -> None:
    limiter = PlatformRateLimiter(max_concurrency=2, min_interval_sec=0.05)
    timestamps: list[float] = []

    async def hit() -> None:
        async with limiter.acquire():
            timestamps.append(time.monotonic())

    await asyncio.gather(hit(), hit(), hit())
    timestamps.sort()
    assert timestamps[1] - timestamps[0] >= 0.04
    assert timestamps[2] - timestamps[1] >= 0.04


@pytest.mark.asyncio
async def test_http_client_retries_get_on_5xx_then_succeeds() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx2.Response(502, text="bad gateway")
        return httpx2.Response(200, json={"ok": True})

    cfg = PlatformConfig(min_interval_sec=0.0, max_retries=2, retry_base_delay=0.01)
    async with AsyncHttpClient(
        Platform.SDUT,
        cfg,
        transport=httpx2.MockTransport(handler),
    ) as client:
        resp = await client.get("https://example.test/api")
        assert resp.status_code == 200
        assert calls == 3


@pytest.mark.asyncio
async def test_http_client_does_not_retry_post_by_default() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(502, text="bad gateway")

    cfg = PlatformConfig(min_interval_sec=0.0, max_retries=3, retry_base_delay=0.01)
    async with AsyncHttpClient(
        Platform.SDUT,
        cfg,
        transport=httpx2.MockTransport(handler),
    ) as client:
        with pytest.raises(UpstreamServerError) as exc_info:
            await client.post("https://example.test/submit", json={"code": "x"})
        assert exc_info.value.status_code == 502
        assert calls == 1


@pytest.mark.asyncio
async def test_http_client_maps_429_and_challenge_and_network_errors() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/429":
            return httpx2.Response(429, headers={"Retry-After": "0.01"})
        if request.url.path == "/cf":
            return httpx2.Response(403, text="<html><title>Just a moment...</title></html>")
        raise httpx2.ConnectError("boom")

    cfg = PlatformConfig(min_interval_sec=0.0, max_retries=0, retry_base_delay=0.0)
    async with AsyncHttpClient(
        Platform.HDU,
        cfg,
        transport=httpx2.MockTransport(handler),
    ) as client:
        with pytest.raises(RateLimitedError) as rl:
            await client.get("https://example.test/429")
        assert rl.value.retry_after == pytest.approx(0.01)

        with pytest.raises(ChallengeRequiredError):
            await client.get("https://example.test/cf")

        with pytest.raises(NetworkError):
            await client.get("https://example.test/net")
