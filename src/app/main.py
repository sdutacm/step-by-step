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
    stats,
    submissions,
    users,
)
from app.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import log, setup_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import async_session_factory
from app.services.auth import sync_superadmins
from app.services.judge import recover_pending_submissions
from app.services.scheduler import worker_loop


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Configured here rather than at import: tests and scripts import this module for
    # create_app(), and only a real server start should open sinks.
    setup_logging(
        level=settings.log_level,
        log_dir=settings.log_dir if settings.log_file_enabled else None,
        retention_days=settings.log_retention_days,
        diagnose=settings.log_diagnose,
    )
    bg_task: asyncio.Task[None] | None = None
    try:
        async with async_session_factory() as db:
            await sync_superadmins(db)
        await recover_pending_submissions()
        if settings.embed_worker:
            bg_task = asyncio.create_task(
                worker_loop(poll_seconds=settings.worker_poll_seconds)
            )
            log.info("startup complete: embedded crawler worker and verdict polling are running")
        else:
            log.info(
                "startup complete: web mode (standalone worker runs via `python -m app.worker`)"
            )
    except Exception:
        # Allow app startup even if DB is not yet migrated (e.g. health check),
        # but never silently: without this line a broken DB looks like a healthy app.
        log.opt(exception=True).error(
            "startup recovery failed; serving without background sync/polling"
        )
        bg_task = None
    try:
        yield
    finally:
        if bg_task is not None and not bg_task.done():
            bg_task.cancel()
        log.info("shutdown complete")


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
    # Added last => outermost, so every request (incl. CORS preflight) gets an id + access line.
    app.add_middleware(RequestContextMiddleware)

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
    app.include_router(stats.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")

    return app


app = create_app(enable_lifespan=True)
