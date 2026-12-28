from __future__ import annotations

import time

import nh3
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.db.models import Problem
from app.db.session import async_session_factory
from app.services.remote_factory import AdapterFactory, default_adapter_factory, problem_to_ref
from app.services.scrape_log import add_scrape_log
from remote.exceptions import RemoteError
from remote.models import Platform

_ALLOWED_TAGS: set[str] = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "img",
    "li",
    "ol",
    "p",
    "pre",
    "span",
    "strong",
    "sub",
    "sup",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}

_ALLOWED_ATTRS: dict[str, set[str]] = {
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
    "span": {"class"},
    "div": {"class"},
    "pre": {"class"},
    "code": {"class"},
}


def sanitize_statement_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    return nh3.clean(
        raw_html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        url_schemes={"http", "https"},
    )


async def fetch_and_cache_statement(
    db: AsyncSession,
    problem: Problem,
    *,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    adapter_factory: AdapterFactory = default_adapter_factory,
) -> Problem:
    """Fetch remote problem statement, sanitize HTML, and cache into problems table."""
    platform = Platform(problem.platform)
    ref = problem_to_ref(problem.platform, problem.remote_problem_key)
    adapter = adapter_factory(platform, session_factory)

    now = utcnow()
    t0 = time.monotonic()
    target = f"{problem.platform}:{problem.remote_problem_key}"
    try:
        async with adapter:
            stmt = await adapter.fetch_problem(ref)
    except (RemoteError, Exception) as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        problem.statement_status = "failed"
        problem.statement_error = str(exc)[:500]
        problem.updated_at = now
        add_scrape_log(
            db,
            category="problem_fetch",
            platform=problem.platform,
            target=target,
            status="failed",
            duration_ms=elapsed_ms,
            summary=f"抓取题面失败：{problem.title}",
            error=str(exc),
            detail={"problem_id": problem.id, "source_url": problem.source_url},
        )
        await db.commit()
        await db.refresh(problem)
        return problem

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    if stmt.title and (
        not problem.title
        or problem.title.startswith(f"{problem.source_label} ")
        or problem.title == problem.remote_problem_key
    ):
        problem.title = stmt.title
    problem.time_limit_ms = stmt.time_limit_ms
    problem.memory_limit_kb = stmt.memory_limit_kb
    problem.statement_json = {
        "description_html": sanitize_statement_html(stmt.description_html),
        "input_html": sanitize_statement_html(stmt.input_html),
        "output_html": sanitize_statement_html(stmt.output_html),
        "samples": [{"input": s.input, "output": s.output} for s in stmt.samples],
        "hint_html": sanitize_statement_html(stmt.hint_html),
    }
    problem.statement_status = "ready"
    problem.statement_error = None
    problem.statement_fetched_at = now
    problem.updated_at = now
    add_scrape_log(
        db,
        category="problem_fetch",
        platform=problem.platform,
        target=target,
        status="success",
        duration_ms=elapsed_ms,
        summary=f"抓取题面成功：{problem.title}（{len(stmt.samples)} 组样例）",
        detail={
            "problem_id": problem.id,
            "samples": len(stmt.samples),
            "time_limit_ms": stmt.time_limit_ms,
            "memory_limit_kb": stmt.memory_limit_kb,
        },
    )
    await db.commit()
    await db.refresh(problem)
    return problem
