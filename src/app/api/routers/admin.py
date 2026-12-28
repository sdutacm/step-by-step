from __future__ import annotations

import time
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_superadmin
from app.api.schemas.auth import ScrapeLogItem, ScrapeLogListResponse, StepsSyncResponse
from app.config import settings
from app.db.base import utcnow
from app.db.models import ScrapeLog, User
from app.db.session import get_db
from app.services.scrape_log import add_scrape_log
from app.services.steps_sync import sync_builtin_steps

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/steps/sync", response_model=StepsSyncResponse)
async def trigger_steps_sync(
    admin: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StepsSyncResponse:
    t0 = time.monotonic()
    summary = await sync_builtin_steps(db, settings.steps_dir)
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    add_scrape_log(
        db,
        category="steps_sync",
        platform="local",
        target=str(settings.steps_dir),
        status="success",
        duration_ms=elapsed_ms,
        summary=(
            f"同步 {summary.lists_synced} 份内置题单，"
            f"{summary.items_synced} 题（新增 {summary.problems_created} 题）"
        ),
        detail={
            "lists_synced": summary.lists_synced,
            "problems_created": summary.problems_created,
            "problems_existing": summary.problems_existing,
            "items_synced": summary.items_synced,
            "duplicates_skipped": summary.duplicates_skipped,
        },
        user_id=admin.id,
    )
    await db.commit()
    return StepsSyncResponse(
        lists_synced=summary.lists_synced,
        problems_created=summary.problems_created,
        problems_existing=summary.problems_existing,
        items_synced=summary.items_synced,
        duplicates_skipped=summary.duplicates_skipped,
    )


@router.get("/scrape-logs", response_model=ScrapeLogListResponse)
async def list_scrape_logs(
    _admin: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    category: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
) -> ScrapeLogListResponse:
    base_stmt = select(ScrapeLog, User.sdut_username).outerjoin(
        User, User.id == ScrapeLog.user_id
    )
    if category:
        base_stmt = base_stmt.where(ScrapeLog.category == category)
    if platform:
        base_stmt = base_stmt.where(ScrapeLog.platform == platform)
    if status:
        base_stmt = base_stmt.where(ScrapeLog.status == status)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                ScrapeLog.target.ilike(q),
                ScrapeLog.summary.ilike(q),
                ScrapeLog.error.ilike(q),
                User.sdut_username.ilike(q),
            )
        )

    total = (
        await db.execute(select(func.count()).select_from(base_stmt.subquery()))
    ).scalar_one()

    rows = (
        await db.execute(
            base_stmt.order_by(ScrapeLog.created_at.desc(), ScrapeLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    items = [
        ScrapeLogItem(
            id=log.id,
            category=log.category,
            platform=log.platform,
            target=log.target,
            status=log.status,
            duration_ms=log.duration_ms,
            summary=log.summary,
            error=log.error,
            detail_json=log.detail_json,
            user_id=log.user_id,
            sdut_username=username,
            created_at=log.created_at,
        )
        for log, username in rows
    ]
    return ScrapeLogListResponse(items=items, total=total, page=page, page_size=page_size)


@router.delete("/scrape-logs")
async def prune_scrape_logs(
    _admin: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    older_than_days: int | None = Query(default=None, ge=1),
) -> dict[str, int]:
    stmt = delete(ScrapeLog)
    if older_than_days is not None:
        cutoff = utcnow() - timedelta(days=older_than_days)
        stmt = stmt.where(ScrapeLog.created_at < cutoff)
    res = await db.execute(stmt)
    await db.commit()
    return {"deleted_count": int(res.rowcount or 0)}
