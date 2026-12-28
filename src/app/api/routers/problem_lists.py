from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_membership, get_current_user, get_org_or_404
from app.api.schemas.problem_lists import (
    ProblemListCloneRequest,
    ProblemListCreateRequest,
    ProblemListDetailResponse,
    ProblemListItemResponse,
    ProblemListItemsReplaceRequest,
    ProblemListSummaryResponse,
    ProblemListUpdateRequest,
)
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import (
    OrgMembership,
    PlanProblemList,
    Problem,
    ProblemList,
    ProblemListItem,
    User,
)
from app.db.session import get_db
from app.services.steps_sync import builtin_step_sort_key, normalize_step_problem

router = APIRouter(prefix="/problem-lists", tags=["problem-lists"])


async def _ensure_can_manage_list(db: AsyncSession, user: User, plist: ProblemList) -> None:
    if user.is_superadmin:
        return
    if plist.org_id is None:
        raise AppError(403, "GLOBAL_LIST_READONLY", "仅超级管理员可修改全局题单")
    mem = await get_active_membership(db, plist.org_id, user.id)
    if mem is None or mem.role != "org_admin":
        raise AppError(403, "ORG_PERMISSION_DENIED", "需要该组织的管理员权限")


async def _ensure_can_view_list(db: AsyncSession, user: User, plist: ProblemList) -> None:
    if user.is_superadmin or plist.org_id is None:
        return
    mem = await get_active_membership(db, plist.org_id, user.id)
    if mem is None:
        raise AppError(403, "LIST_ACCESS_DENIED", "无权查看该组织私有题单")


async def _get_list_or_404(db: AsyncSession, list_id: int) -> ProblemList:
    plist = (
        await db.execute(select(ProblemList).where(ProblemList.id == list_id))
    ).scalar_one_or_none()
    if plist is None:
        raise AppError(404, "PROBLEM_LIST_NOT_FOUND", "题单不存在")
    return plist


async def _build_detail_response(
    db: AsyncSession, plist: ProblemList
) -> ProblemListDetailResponse:
    rows = (
        await db.execute(
            select(ProblemListItem, Problem)
            .join(Problem, Problem.id == ProblemListItem.problem_id)
            .where(ProblemListItem.list_id == plist.id)
            .order_by(ProblemListItem.position.asc())
        )
    ).all()
    items = [
        ProblemListItemResponse(
            id=item.id,
            problem_id=prob.id,
            platform=prob.platform,
            source_label=prob.source_label,
            remote_problem_key=prob.remote_problem_key,
            title=item.custom_title or prob.title,
            source_url=prob.source_url,
            specialty=item.specialty,
            topic=item.topic,
            position=item.position,
        )
        for item, prob in rows
    ]
    return ProblemListDetailResponse(
        id=plist.id,
        org_id=plist.org_id,
        slug=plist.slug,
        title=plist.title,
        description=plist.description,
        is_builtin=plist.is_builtin,
        cloned_from_id=plist.cloned_from_id,
        updated_at=plist.updated_at,
        items=items,
    )


@router.get("", response_model=list[ProblemListSummaryResponse])
async def list_problem_lists(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    scope: str | None = Query(default=None, pattern=r"^(global|org|all)$"),
    org_id: int | None = Query(default=None),
) -> list[ProblemListSummaryResponse]:
    stmt = select(ProblemList)
    if scope == "global":
        stmt = stmt.where(ProblemList.org_id.is_(None))
    elif scope == "org":
        if org_id is None:
            raise AppError(400, "ORG_ID_REQUIRED", "查询组织题单需指定 org_id")
        if not current_user.is_superadmin:
            mem = await get_active_membership(db, org_id, current_user.id)
            if mem is None:
                raise AppError(403, "ORG_ACCESS_DENIED", "你不是该组织的成员")
        stmt = stmt.where(ProblemList.org_id == org_id)
    else:
        if org_id is not None:
            if not current_user.is_superadmin:
                mem = await get_active_membership(db, org_id, current_user.id)
                if mem is None:
                    raise AppError(403, "ORG_ACCESS_DENIED", "你不是该组织的成员")
            stmt = stmt.where(or_(ProblemList.org_id.is_(None), ProblemList.org_id == org_id))
        elif not current_user.is_superadmin:
            my_org_ids = (
                await db.execute(
                    select(OrgMembership.org_id).where(
                        OrgMembership.user_id == current_user.id,
                        OrgMembership.status == "active",
                    )
                )
            ).scalars().all()
            if my_org_ids:
                stmt = stmt.where(
                    or_(ProblemList.org_id.is_(None), ProblemList.org_id.in_(my_org_ids))
                )
            else:
                stmt = stmt.where(ProblemList.org_id.is_(None))

    lists = list(
        (
            await db.execute(stmt.order_by(ProblemList.is_builtin.desc(), ProblemList.id.asc()))
        ).scalars().all()
    )
    if not lists:
        return []

    lists.sort(
        key=lambda p: (
            0 if p.is_builtin else 1,
            builtin_step_sort_key(p.title, p.slug) if p.is_builtin else (0, ""),
            p.id,
        )
    )

    counts_rows = (
        await db.execute(
            select(ProblemListItem.list_id, func.count(ProblemListItem.id))
            .where(ProblemListItem.list_id.in_([p.id for p in lists]))
            .group_by(ProblemListItem.list_id)
        )
    ).all()
    count_map = {lid: cnt for lid, cnt in counts_rows}

    return [
        ProblemListSummaryResponse(
            id=p.id,
            org_id=p.org_id,
            slug=p.slug,
            title=p.title,
            description=p.description,
            is_builtin=p.is_builtin,
            cloned_from_id=p.cloned_from_id,
            item_count=count_map.get(p.id, 0),
            updated_at=p.updated_at,
        )
        for p in lists
    ]


@router.post("", response_model=ProblemListDetailResponse, status_code=201)
async def create_problem_list(
    payload: ProblemListCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProblemListDetailResponse:
    if payload.org_id is None:
        if not current_user.is_superadmin:
            raise AppError(403, "SUPERADMIN_REQUIRED", "仅超级管理员可创建全局题单")
    else:
        await get_org_or_404(db, payload.org_id)
        if not current_user.is_superadmin:
            mem = await get_active_membership(db, payload.org_id, current_user.id)
            if mem is None or mem.role != "org_admin":
                raise AppError(403, "ORG_PERMISSION_DENIED", "需要该组织的管理员权限")

    plist = ProblemList(
        org_id=payload.org_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        is_builtin=False,
        created_by=current_user.id,
    )
    db.add(plist)
    await db.commit()
    await db.refresh(plist)
    return await _build_detail_response(db, plist)


@router.get("/{list_id}", response_model=ProblemListDetailResponse)
async def get_problem_list(
    list_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProblemListDetailResponse:
    plist = await _get_list_or_404(db, list_id)
    await _ensure_can_view_list(db, current_user, plist)
    return await _build_detail_response(db, plist)


@router.patch("/{list_id}", response_model=ProblemListDetailResponse)
async def update_problem_list(
    list_id: int,
    payload: ProblemListUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProblemListDetailResponse:
    plist = await _get_list_or_404(db, list_id)
    await _ensure_can_manage_list(db, current_user, plist)
    if payload.title is not None:
        plist.title = payload.title.strip()
    if payload.description is not None:
        plist.description = payload.description.strip()
    plist.updated_at = utcnow()
    await db.commit()
    await db.refresh(plist)
    return await _build_detail_response(db, plist)


@router.delete("/{list_id}")
async def delete_problem_list(
    list_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool]:
    plist = await _get_list_or_404(db, list_id)
    await _ensure_can_manage_list(db, current_user, plist)

    bound_count = (
        await db.execute(
            select(func.count(PlanProblemList.plan_id)).where(PlanProblemList.list_id == list_id)
        )
    ).scalar_one()
    if bound_count > 0:
        raise AppError(409, "LIST_BOUND_TO_PLAN", "该题单已被计划绑定，请先从相关计划中解除绑定")

    await db.delete(plist)
    await db.commit()
    return {"ok": True}


@router.post("/{list_id}/clone", response_model=ProblemListDetailResponse, status_code=201)
async def clone_problem_list(
    list_id: int,
    payload: ProblemListCloneRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProblemListDetailResponse:
    source_list = await _get_list_or_404(db, list_id)
    await _ensure_can_view_list(db, current_user, source_list)

    await get_org_or_404(db, payload.target_org_id)
    if not current_user.is_superadmin:
        mem = await get_active_membership(db, payload.target_org_id, current_user.id)
        if mem is None or mem.role != "org_admin":
            raise AppError(403, "ORG_PERMISSION_DENIED", "需要目标组织的管理员权限")

    cloned = ProblemList(
        org_id=payload.target_org_id,
        title=(payload.title.strip() if payload.title else f"{source_list.title} (副本)"),
        description=source_list.description,
        is_builtin=False,
        cloned_from_id=source_list.id,
        created_by=current_user.id,
    )
    db.add(cloned)
    await db.flush()

    source_items = (
        await db.execute(
            select(ProblemListItem)
            .where(ProblemListItem.list_id == source_list.id)
            .order_by(ProblemListItem.position.asc())
        )
    ).scalars().all()
    for item in source_items:
        db.add(
            ProblemListItem(
                list_id=cloned.id,
                problem_id=item.problem_id,
                specialty=item.specialty,
                topic=item.topic,
                custom_title=item.custom_title,
                position=item.position,
            )
        )

    await db.commit()
    await db.refresh(cloned)
    return await _build_detail_response(db, cloned)


@router.put("/{list_id}/items", response_model=ProblemListDetailResponse)
async def replace_problem_list_items(
    list_id: int,
    payload: ProblemListItemsReplaceRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProblemListDetailResponse:
    plist = await _get_list_or_404(db, list_id)
    await _ensure_can_manage_list(db, current_user, plist)

    now = utcnow()
    await db.execute(delete(ProblemListItem).where(ProblemListItem.list_id == plist.id))

    seen: set[tuple[str, str]] = set()
    position = 0
    for item in payload.items:
        try:
            norm = normalize_step_problem(item.source, item.problem_id)
        except ValueError as exc:
            raise AppError(400, "INVALID_PROBLEM_SPEC", str(exc)) from exc

        pkey = (norm.platform, norm.remote_problem_key)
        if pkey in seen:
            continue
        seen.add(pkey)

        prob = (
            await db.execute(
                select(Problem).where(
                    Problem.platform == norm.platform,
                    Problem.remote_problem_key == norm.remote_problem_key,
                )
            )
        ).scalar_one_or_none()
        display_title = item.title.strip() or norm.remote_problem_key
        if prob is None:
            prob = Problem(
                platform=norm.platform,
                remote_problem_key=norm.remote_problem_key,
                source_label=norm.source_label,
                title=display_title,
                source_url=norm.source_url,
                statement_status="pending",
                created_at=now,
                updated_at=now,
            )
            db.add(prob)
            await db.flush()

        db.add(
            ProblemListItem(
                list_id=plist.id,
                problem_id=prob.id,
                specialty=item.specialty.strip(),
                topic=item.topic.strip(),
                custom_title=display_title if display_title != prob.title else None,
                position=position,
            )
        )
        position += 1

    plist.updated_at = now
    await db.commit()
    await db.refresh(plist)
    return await _build_detail_response(db, plist)
