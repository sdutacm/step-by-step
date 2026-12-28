from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_superadmin
from app.api.schemas.auth import StepsSyncResponse
from app.config import settings
from app.db.models import User
from app.db.session import get_db
from app.services.steps_sync import sync_builtin_steps

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/steps/sync", response_model=StepsSyncResponse)
async def trigger_steps_sync(
    _admin: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StepsSyncResponse:
    summary = await sync_builtin_steps(db, settings.steps_dir)
    return StepsSyncResponse(
        lists_synced=summary.lists_synced,
        problems_created=summary.problems_created,
        problems_existing=summary.problems_existing,
        items_synced=summary.items_synced,
        duplicates_skipped=summary.duplicates_skipped,
    )
