from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import ScrapeLog

logger = logging.getLogger(__name__)


def add_scrape_log(
    db: AsyncSession,
    *,
    category: str,
    platform: str,
    target: str,
    status: str,
    duration_ms: int | None = None,
    summary: str = "",
    error: str | None = None,
    detail: dict[str, Any] | None = None,
    user_id: int | None = None,
) -> ScrapeLog:
    """Attach a ScrapeLog record to the current DB session (committed with caller)."""
    log = ScrapeLog(
        category=category,
        platform=platform,
        target=target[:128],
        status=status,
        duration_ms=duration_ms,
        summary=summary[:512],
        error=error[:2000] if error else None,
        detail_json=detail,
        user_id=user_id,
        created_at=utcnow(),
    )
    db.add(log)
    return log
