from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import log
from app.db.base import utcnow
from app.db.models import ScrapeLog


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
    """Attach a ScrapeLog record to the current DB session (committed with caller).

    Also emits a diagnostic log line with the same fields, so every sync/submit
    outcome lands in both the admin audit table and the log file without callers
    having to log twice.
    """
    entry = ScrapeLog(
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
    db.add(entry)
    log.log(
        "WARNING" if status == "failed" else "INFO",
        "scrape [{category}] {platform} {target} -> {status} in {duration_ms}ms: {summary}",
        category=category,
        platform=platform,
        target=target[:128],
        status=status,
        duration_ms=duration_ms,
        summary=summary,
    )
    if error:
        log.debug("scrape error detail: {}", error[:500])
    return entry
