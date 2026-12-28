from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import (
    admin,
    auth,
    orgs,
    plans,
    problem_lists,
    problems,
    remote_bindings,
    submissions,
    users,
)
from app.config import settings
from app.core.errors import register_exception_handlers
from app.services.judge import recover_pending_submissions
from app.services.sync import periodic_sync_loop


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    bg_task: asyncio.Task[None] | None = None
    try:
        await recover_pending_submissions()
        bg_task = asyncio.create_task(periodic_sync_loop())
    except Exception:
        # Allow app startup even if DB is not yet migrated (e.g. health check)
        bg_task = None
    try:
        yield
    finally:
        if bg_task is not None and not bg_task.done():
            bg_task.cancel()


def create_app(*, enable_lifespan: bool = False) -> FastAPI:
    app = FastAPI(
        title="Step-by-Step API",
        version="0.1.0",
        lifespan=_lifespan if enable_lifespan else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.get("/api/v1/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(orgs.router, prefix="/api/v1")
    app.include_router(problem_lists.router, prefix="/api/v1")
    app.include_router(problems.router, prefix="/api/v1")
    app.include_router(remote_bindings.router, prefix="/api/v1")
    app.include_router(submissions.router, prefix="/api/v1")
    app.include_router(plans.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")

    return app


app = create_app(enable_lifespan=True)
