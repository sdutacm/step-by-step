from __future__ import annotations

import re
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from app.main import create_app


def _lines(records: list[Any], contains: str) -> list[str]:
    return [str(m) for m in records if contains in str(m)]


@pytest.mark.asyncio
async def test_request_id_is_echoed_and_attached_to_access_log(
    api_client: AsyncClient, log_messages: list[Any]
) -> None:
    resp = await api_client.get("/api/v1/health", headers={"X-Request-ID": "req-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-123"

    generated = await api_client.get("/api/v1/health")
    assert re.fullmatch(r"[0-9a-f]{12}", generated.headers["X-Request-ID"])

    access = [m for m in log_messages if "GET /api/v1/health -> 200" in str(m)]
    assert len(access) == 2
    assert access[0].record["extra"]["request_id"] == "req-123"
    assert access[1].record["extra"]["request_id"] == generated.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_unhandled_exception_returns_json_500_and_logs_traceback(
    log_messages: list[Any],
) -> None:
    app = create_app()

    @app.get("/boom")
    async def boom() -> dict[str, str]:
        raise RuntimeError("kaboom")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        resp = await client.get("/boom")

    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "INTERNAL_ERROR"

    errors = [m for m in log_messages if m.record["level"].name == "ERROR"]
    assert len(_lines(errors, "Unhandled exception on GET /boom")) == 1
    assert errors[0].record["exception"] is not None  # traceback preserved
    assert _lines(log_messages, "GET /boom -> 500")
