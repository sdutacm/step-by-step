from __future__ import annotations

import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import log, request_id_ctx


class RequestContextMiddleware:
    """Assign/propagate ``X-Request-ID`` and emit one access line per request.

    Pure ASGI on purpose: ``BaseHTTPMiddleware`` wraps streaming responses and is a
    known source of trouble for SSE endpoints (judge status stream).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = next(
            (v.decode() for k, v in scope["headers"] if k == b"x-request-id"), None
        ) or uuid.uuid4().hex[:12]
        # Also stash in scope state: the Starlette 500 handler runs *outside* this
        # middleware, after the contextvar has been reset.
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_ctx.set(request_id)

        status = 500
        started = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                raw = message.setdefault("headers", [])
                raw.append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            # Context (request_id / user_id) is still bound here, unlike in the outer 500 handler.
            log.opt(exception=True).error(
                "Unhandled exception on {method} {path}", method=scope["method"], path=scope["path"]
            )
            raise
        finally:
            # Log while the contextvar is still set, then reset.
            query = scope.get("query_string", b"").decode(errors="replace")
            log.info(
                "{method} {path}{query} -> {status} in {ms:.0f}ms",
                method=scope["method"],
                path=scope["path"],
                query=f"?{query}" if query else "",
                status=status,
                ms=(time.perf_counter() - started) * 1000,
            )
            request_id_ctx.reset(token)
