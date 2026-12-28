from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_active_membership, get_current_user
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.api.schemas.problems import (
    SubmissionCreateRequest,
    SubmissionFeedItem,
    SubmissionFeedResponse,
    SubmissionResponse,
)
from app.core.errors import AppError
from app.db.models import OrgMembership, Problem, Submission, User
from app.db.session import get_db
from app.services.judge import _status_payload, event_bus, format_sse, submit_code
from app.services.remote_factory import AdapterFactory
from remote.models import Verdict

router = APIRouter(prefix="/submissions", tags=["submissions"])


def _encode_feed_cursor(submitted_at: datetime, sub_id: int) -> str:
    dt = submitted_at if submitted_at.tzinfo is not None else submitted_at.replace(tzinfo=UTC)
    raw = f"{dt.isoformat()}|{sub_id}".encode()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_feed_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        ts_str, id_str = decoded.rsplit("|", 1)
        dt = datetime.fromisoformat(ts_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt, int(id_str)
    except Exception as exc:
        raise AppError(400, "INVALID_CURSOR", "无效的分页游标") from exc


async def _can_view_user_code(db: AsyncSession, viewer: User, target_user_id: int) -> bool:
    if viewer.is_superadmin or viewer.id == target_user_id:
        return True
    admin_org_ids = (
        await db.execute(
            select(OrgMembership.org_id).where(
                OrgMembership.user_id == viewer.id,
                OrgMembership.role == "org_admin",
                OrgMembership.status == "active",
            )
        )
    ).scalars().all()
    if not admin_org_ids:
        return False
    shared = (
        await db.execute(
            select(OrgMembership.id).where(
                OrgMembership.org_id.in_(admin_org_ids),
                OrgMembership.user_id == target_user_id,
                OrgMembership.status == "active",
            )
        )
    ).first()
    return shared is not None


def _sub_to_response(sub: Submission, *, include_code: bool) -> SubmissionResponse:
    return SubmissionResponse(
        id=sub.id,
        user_id=sub.user_id,
        problem_id=sub.problem_id,
        platform=sub.platform,
        remote_run_id=sub.remote_run_id,
        source=sub.source,
        verdict=sub.verdict,
        raw_verdict=sub.raw_verdict,
        language=sub.language,
        time_ms=sub.time_ms,
        memory_kb=sub.memory_kb,
        compile_info=sub.compile_info,
        remote_url=sub.remote_url,
        submitted_at=sub.submitted_at,
        can_view_code=include_code and sub.code is not None,
        code=sub.code if include_code else None,
    )


@router.post("", response_model=SubmissionResponse, status_code=201)
async def create_submission(
    payload: SubmissionCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> SubmissionResponse:
    problem = (
        await db.execute(select(Problem).where(Problem.id == payload.problem_id))
    ).scalar_one_or_none()
    if problem is None:
        raise AppError(404, "PROBLEM_NOT_FOUND", "题目不存在")

    sub = await submit_code(
        db,
        user_id=current_user.id,
        problem=problem,
        language_id=payload.language_id,
        code=payload.code,
        session_factory=session_factory,
        adapter_factory=adapter_factory,
    )
    return _sub_to_response(sub, include_code=True)


@router.get("", response_model=list[SubmissionResponse])
async def list_submissions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: int | None = Query(default=None),
    problem_id: int | None = Query(default=None),
    verdict: str | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
) -> list[SubmissionResponse]:
    target_user_id = user_id if user_id is not None else current_user.id
    can_view_code = await _can_view_user_code(db, current_user, target_user_id)

    # Check if viewer can at least see submission metadata (self, superadmin, or same org)
    if not can_view_code:
        my_org_ids = (
            await db.execute(
                select(OrgMembership.org_id).where(
                    OrgMembership.user_id == current_user.id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
        same_org = (
            (
                await db.execute(
                    select(OrgMembership.id).where(
                        OrgMembership.org_id.in_(my_org_ids),
                        OrgMembership.user_id == target_user_id,
                        OrgMembership.status == "active",
                    )
                )
            ).first()
            if my_org_ids
            else None
        )
        if same_org is None:
            raise AppError(403, "SUBMISSION_ACCESS_DENIED", "无权查看该用户的提交记录")

    stmt = select(Submission).where(Submission.user_id == target_user_id)
    if problem_id is not None:
        stmt = stmt.where(Submission.problem_id == problem_id)
    if verdict:
        stmt = stmt.where(Submission.verdict == verdict)
    if source:
        stmt = stmt.where(Submission.source == source)

    subs = (
        await db.execute(
            stmt.order_by(Submission.submitted_at.desc(), Submission.id.desc()).limit(limit)
        )
    ).scalars().all()
    return [_sub_to_response(s, include_code=can_view_code) for s in subs]


@router.get("/feed", response_model=SubmissionFeedResponse)
async def list_submissions_feed(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    org_id: int | None = Query(default=None),
    only_mine: bool = Query(default=False),
    platform: str | None = Query(default=None),
    verdict: str | None = Query(default=None),
    source: str | None = Query(default=None),
    search: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    page_size: int = Query(default=30, ge=1, le=100),
) -> SubmissionFeedResponse:
    # Determine visible user scope and admin orgs for code visibility
    admin_org_ids: set[int] = set()
    if not current_user.is_superadmin:
        admin_org_ids = set(
            (
                await db.execute(
                    select(OrgMembership.org_id).where(
                        OrgMembership.user_id == current_user.id,
                        OrgMembership.role == "org_admin",
                        OrgMembership.status == "active",
                    )
                )
            ).scalars().all()
        )

    member_meta_by_uid: dict[int, tuple[str, str]] = {}
    admin_visible_uids: set[int] = set()

    if only_mine:
        allowed_user_ids: list[int] = [current_user.id]
        if org_id is not None:
            mem = await get_active_membership(db, org_id, current_user.id)
            if mem is not None:
                member_meta_by_uid[current_user.id] = (mem.display_name, mem.student_id)
    elif org_id is not None:
        if not current_user.is_superadmin:
            my_mem = await get_active_membership(db, org_id, current_user.id)
            if my_mem is None:
                raise AppError(403, "ORG_ACCESS_DENIED", "你不是该组织的成员")
        org_mems = (
            await db.execute(
                select(OrgMembership).where(
                    OrgMembership.org_id == org_id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
        allowed_user_ids = [m.user_id for m in org_mems]
        for m in org_mems:
            member_meta_by_uid[m.user_id] = (m.display_name, m.student_id)
        if current_user.is_superadmin or org_id in admin_org_ids:
            admin_visible_uids = set(allowed_user_ids)
    else:
        my_org_ids = (
            await db.execute(
                select(OrgMembership.org_id).where(
                    OrgMembership.user_id == current_user.id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
        if not my_org_ids:
            allowed_user_ids = [current_user.id]
        else:
            peer_mems = (
                await db.execute(
                    select(OrgMembership).where(
                        OrgMembership.org_id.in_(my_org_ids),
                        OrgMembership.status == "active",
                    )
                )
            ).scalars().all()
            allowed_set: set[int] = {current_user.id}
            for m in peer_mems:
                allowed_set.add(m.user_id)
                if m.user_id not in member_meta_by_uid and (m.display_name or m.student_id):
                    member_meta_by_uid[m.user_id] = (m.display_name, m.student_id)
                if current_user.is_superadmin or m.org_id in admin_org_ids:
                    admin_visible_uids.add(m.user_id)
            allowed_user_ids = list(allowed_set)

    if not allowed_user_ids:
        return SubmissionFeedResponse(
            items=[], page_size=page_size, next_cursor=None, has_more=False
        )

    base_stmt = (
        select(Submission, User, Problem)
        .join(User, User.id == Submission.user_id)
        .join(Problem, Problem.id == Submission.problem_id)
        .where(Submission.user_id.in_(allowed_user_ids))
    )
    if platform:
        base_stmt = base_stmt.where(Submission.platform == platform)
    if verdict:
        base_stmt = base_stmt.where(Submission.verdict == verdict)
    if source:
        base_stmt = base_stmt.where(Submission.source == source)
    if search and search.strip():
        q = f"%{search.strip()}%"
        matched_member_uids = [
            uid
            for uid, (dname, sid) in member_meta_by_uid.items()
            if search.strip().lower() in dname.lower() or search.strip().lower() in sid.lower()
        ]
        search_conds = [
            User.sdut_username.ilike(q),
            User.nickname.ilike(q),
            Problem.title.ilike(q),
            Problem.remote_problem_key.ilike(q),
        ]
        if matched_member_uids:
            search_conds.append(Submission.user_id.in_(matched_member_uids))
        base_stmt = base_stmt.where(or_(*search_conds))

    if cursor:
        cursor_dt, cursor_id = _decode_feed_cursor(cursor)
        base_stmt = base_stmt.where(
            tuple_(Submission.submitted_at, Submission.id) < (cursor_dt, cursor_id)
        )

    rows = (
        await db.execute(
            base_stmt.order_by(Submission.submitted_at.desc(), Submission.id.desc()).limit(
                page_size + 1
            )
        )
    ).all()
    has_more = len(rows) > page_size
    rows = rows[:page_size]

    items: list[SubmissionFeedItem] = []
    for sub, user, prob in rows:
        dname, sid = member_meta_by_uid.get(user.id, ("", ""))
        display_name = dname or user.nickname or user.sdut_username
        can_view = sub.code is not None and (
            current_user.is_superadmin
            or sub.user_id == current_user.id
            or sub.user_id in admin_visible_uids
        )
        items.append(
            SubmissionFeedItem(
                id=sub.id,
                user_id=user.id,
                sdut_username=user.sdut_username,
                display_name=display_name,
                student_id=sid,
                problem_id=prob.id,
                platform=prob.platform,
                source_label=prob.source_label,
                remote_problem_key=prob.remote_problem_key,
                problem_title=prob.title,
                remote_run_id=sub.remote_run_id,
                source=sub.source,
                verdict=sub.verdict,
                raw_verdict=sub.raw_verdict,
                language=sub.language,
                time_ms=sub.time_ms,
                memory_kb=sub.memory_kb,
                remote_url=sub.remote_url,
                submitted_at=sub.submitted_at,
                can_view_code=can_view,
            )
        )

    next_cursor = (
        _encode_feed_cursor(rows[-1][0].submitted_at, rows[-1][0].id)
        if has_more and rows
        else None
    )
    return SubmissionFeedResponse(
        items=items,
        page_size=page_size,
        next_cursor=next_cursor,
        has_more=has_more,
    )


@router.get("/{submission_id}", response_model=SubmissionResponse)
async def get_submission(
    submission_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubmissionResponse:
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if sub is None:
        raise AppError(404, "SUBMISSION_NOT_FOUND", "提交记录不存在")

    can_view_code = await _can_view_user_code(db, current_user, sub.user_id)
    if not can_view_code:
        raise AppError(403, "SUBMISSION_ACCESS_DENIED", "无权查看该提交详情")
    return _sub_to_response(sub, include_code=True)


@router.get("/{submission_id}/events")
async def stream_submission_events(
    submission_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if sub is None:
        raise AppError(404, "SUBMISSION_NOT_FOUND", "提交记录不存在")

    if not await _can_view_user_code(db, current_user, sub.user_id):
        raise AppError(403, "SUBMISSION_ACCESS_DENIED", "无权订阅该提交状态")

    initial_payload = _status_payload(sub)
    already_final = (
        Verdict(sub.verdict).is_final if sub.verdict in Verdict._value2member_map_ else True
    )

    async def event_generator() -> AsyncIterator[str]:
        yield format_sse("status", initial_payload)
        if already_final:
            yield format_sse("done", {"submission_id": submission_id})
            return

        queue = event_bus.subscribe(submission_id)
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield format_sse(msg["event"], msg["data"])
                if msg["event"] == "done":
                    break
        finally:
            event_bus.unsubscribe(submission_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
