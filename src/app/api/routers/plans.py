from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import (
    get_active_membership,
    get_current_user,
    require_org_admin,
    require_org_member,
)
from app.api.routers.problems import get_adapter_factory, get_session_factory
from app.api.schemas.plans import (
    PlanBoundListSummary,
    PlanCreateRequest,
    PlanDetailResponse,
    PlanMatrixResponse,
    PlanSummaryResponse,
    PlanUpdateRequest,
    SyncTriggerResponse,
)
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import (
    Organization,
    OrgMembership,
    Plan,
    PlanMember,
    PlanProblemList,
    ProblemList,
    ProblemListItem,
    User,
    UserProblemProgress,
)
from app.db.session import get_db
from app.services.matrix import build_plan_matrix, export_plan_matrix
from app.services.remote_factory import AdapterFactory
from app.services.sync import sync_plan_members

router = APIRouter(tags=["plans"])


async def _get_plan_or_404(db: AsyncSession, plan_id: int) -> Plan:
    plan = (await db.execute(select(Plan).where(Plan.id == plan_id))).scalar_one_or_none()
    if plan is None:
        raise AppError(404, "PLAN_NOT_FOUND", "计划不存在")
    return plan


async def _is_plan_admin(db: AsyncSession, user: User, plan: Plan) -> bool:
    if user.is_superadmin:
        return True
    mem = await get_active_membership(db, plan.org_id, user.id)
    return mem is not None and mem.role == "org_admin"


async def _require_plan_admin(db: AsyncSession, user: User, plan: Plan) -> None:
    if not await _is_plan_admin(db, user, plan):
        raise AppError(403, "ORG_PERMISSION_DENIED", "需要该计划所属组织的管理员权限")


async def _require_plan_viewer(db: AsyncSession, user: User, plan: Plan) -> bool:
    """Return True if viewer is an admin of this plan, False if regular plan member."""
    if await _is_plan_admin(db, user, plan):
        return True
    if plan.include_all_members:
        mem = await get_active_membership(db, plan.org_id, user.id)
        if mem is not None:
            return False
        raise AppError(403, "PLAN_ACCESS_DENIED", "你不是该计划所属组织的成员")
    is_member = (
        await db.execute(
            select(PlanMember.user_id).where(
                PlanMember.plan_id == plan.id,
                PlanMember.user_id == user.id,
            )
        )
    ).first()
    if is_member is None:
        raise AppError(403, "PLAN_ACCESS_DENIED", "你未参与该计划")
    return False


async def _validate_bindable_lists(
    db: AsyncSession, org_id: int, list_ids: list[int]
) -> list[int]:
    deduped = list(dict.fromkeys(list_ids))
    if not deduped:
        raise AppError(400, "EMPTY_PLAN_LISTS", "计划至少需要绑定一个题单")
    lists = (
        await db.execute(select(ProblemList).where(ProblemList.id.in_(deduped)))
    ).scalars().all()
    by_id = {p.id: p for p in lists}
    for lid in deduped:
        plist = by_id.get(lid)
        if plist is None:
            raise AppError(404, "PROBLEM_LIST_NOT_FOUND", f"题单 {lid} 不存在")
        if plist.org_id is not None and plist.org_id != org_id:
            raise AppError(403, "LIST_ORG_MISMATCH", f"无法绑定其他组织的私有题单 {lid}")
    return deduped


async def _validate_org_users(db: AsyncSession, org_id: int, user_ids: list[int]) -> list[int]:
    deduped = list(dict.fromkeys(user_ids))
    if not deduped:
        return []
    valid_ids = set(
        (
            await db.execute(
                select(OrgMembership.user_id).where(
                    OrgMembership.org_id == org_id,
                    OrgMembership.user_id.in_(deduped),
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
    )
    return [uid for uid in deduped if uid in valid_ids]


async def _build_plan_detail(db: AsyncSession, plan: Plan) -> PlanDetailResponse:
    list_rows = (
        await db.execute(
            select(ProblemList, func.count(ProblemListItem.id))
            .join(PlanProblemList, PlanProblemList.list_id == ProblemList.id)
            .outerjoin(ProblemListItem, ProblemListItem.list_id == ProblemList.id)
            .where(PlanProblemList.plan_id == plan.id)
            .group_by(ProblemList.id, PlanProblemList.position)
            .order_by(PlanProblemList.position.asc())
        )
    ).all()
    if plan.include_all_members:
        member_ids = (
            await db.execute(
                select(OrgMembership.user_id)
                .where(
                    OrgMembership.org_id == plan.org_id,
                    OrgMembership.status == "active",
                )
                .order_by(OrgMembership.user_id.asc())
            )
        ).scalars().all()
    else:
        member_ids = (
            await db.execute(
                select(PlanMember.user_id)
                .where(PlanMember.plan_id == plan.id)
                .order_by(PlanMember.user_id.asc())
            )
        ).scalars().all()
    return PlanDetailResponse(
        id=plan.id,
        org_id=plan.org_id,
        title=plan.title,
        description=plan.description,
        start_at=plan.start_at,
        end_at=plan.end_at,
        include_all_members=plan.include_all_members,
        hide_others_progress=plan.hide_others_progress,
        status=plan.status,
        last_synced_at=plan.last_synced_at,
        lists=[
            PlanBoundListSummary(list_id=pl.id, title=pl.title, item_count=cnt)
            for pl, cnt in list_rows
        ],
        member_ids=list(member_ids),
        updated_at=plan.updated_at,
    )


@router.get("/orgs/{org_id}/plans", response_model=list[PlanSummaryResponse])
async def list_org_plans(
    org: Annotated[Organization, Depends(require_org_member)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PlanSummaryResponse]:
    mem = await get_active_membership(db, org.id, current_user.id)
    is_admin = current_user.is_superadmin or (mem is not None and mem.role == "org_admin")

    stmt = select(Plan).where(Plan.org_id == org.id)
    if not is_admin:
        stmt = (
            stmt.outerjoin(
                PlanMember,
                (PlanMember.plan_id == Plan.id) & (PlanMember.user_id == current_user.id),
            )
            .where(or_(Plan.include_all_members.is_(True), PlanMember.user_id.is_not(None)))
        )

    plans = (await db.execute(stmt.order_by(Plan.id.desc()))).scalars().all()
    org_active_member_ids = list(
        (
            await db.execute(
                select(OrgMembership.user_id).where(
                    OrgMembership.org_id == org.id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
    )

    results: list[PlanSummaryResponse] = []
    for p in plans:
        list_count = (
            await db.execute(
                select(func.count(PlanProblemList.list_id)).where(PlanProblemList.plan_id == p.id)
            )
        ).scalar_one()
        if p.include_all_members:
            member_ids = org_active_member_ids
        else:
            member_ids = list(
                (
                    await db.execute(
                        select(PlanMember.user_id).where(PlanMember.plan_id == p.id)
                    )
                ).scalars().all()
            )
        problem_ids = list(
            (
                await db.execute(
                    select(func.distinct(ProblemListItem.problem_id))
                    .join(PlanProblemList, PlanProblemList.list_id == ProblemListItem.list_id)
                    .where(PlanProblemList.plan_id == p.id)
                )
            ).scalars().all()
        )
        member_count = len(member_ids)
        problem_count = len(problem_ids)

        solved_pairs = 0
        submission_count = 0
        if member_ids and problem_ids:
            agg_row = (
                await db.execute(
                    select(
                        func.coalesce(
                            func.sum(case((UserProblemProgress.is_solved.is_(True), 1), else_=0)),
                            0,
                        ),
                        func.coalesce(func.sum(UserProblemProgress.attempt_count), 0),
                    ).where(
                        UserProblemProgress.user_id.in_(member_ids),
                        UserProblemProgress.problem_id.in_(problem_ids),
                    )
                )
            ).one()
            solved_pairs = int(agg_row[0] or 0)
            submission_count = int(agg_row[1] or 0)

        total_cells = member_count * problem_count
        pass_rate = round(solved_pairs * 100.0 / total_cells, 1) if total_cells > 0 else 0.0

        results.append(
            PlanSummaryResponse(
                id=p.id,
                org_id=p.org_id,
                title=p.title,
                description=p.description,
                start_at=p.start_at,
                end_at=p.end_at,
                include_all_members=p.include_all_members,
                hide_others_progress=p.hide_others_progress,
                status=p.status,
                last_synced_at=p.last_synced_at,
                list_count=list_count,
                member_count=member_count,
                problem_count=problem_count,
                solved_pairs=solved_pairs,
                submission_count=submission_count,
                pass_rate=pass_rate,
                updated_at=p.updated_at,
            )
        )
    return results


@router.post("/orgs/{org_id}/plans", response_model=PlanDetailResponse, status_code=201)
async def create_plan(
    payload: PlanCreateRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PlanDetailResponse:
    valid_list_ids = await _validate_bindable_lists(db, org.id, payload.list_ids)
    include_all = (
        payload.include_all_members
        if payload.include_all_members is not None
        else len(payload.user_ids) == 0
    )
    valid_user_ids = [] if include_all else await _validate_org_users(db, org.id, payload.user_ids)

    plan = Plan(
        org_id=org.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        start_at=payload.start_at,
        end_at=payload.end_at,
        include_all_members=include_all,
        hide_others_progress=payload.hide_others_progress,
        created_by=current_user.id,
    )
    db.add(plan)
    await db.flush()

    for pos, lid in enumerate(valid_list_ids):
        db.add(PlanProblemList(plan_id=plan.id, list_id=lid, position=pos))
    for uid in valid_user_ids:
        db.add(PlanMember(plan_id=plan.id, user_id=uid))

    await db.commit()
    await db.refresh(plan)
    return await _build_plan_detail(db, plan)


@router.get("/plans/{plan_id}", response_model=PlanDetailResponse)
async def get_plan(
    plan_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PlanDetailResponse:
    plan = await _get_plan_or_404(db, plan_id)
    await _require_plan_viewer(db, current_user, plan)
    return await _build_plan_detail(db, plan)


@router.patch("/plans/{plan_id}", response_model=PlanDetailResponse)
async def update_plan(
    plan_id: int,
    payload: PlanUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PlanDetailResponse:
    plan = await _get_plan_or_404(db, plan_id)
    await _require_plan_admin(db, current_user, plan)

    if payload.title is not None:
        plan.title = payload.title.strip()
    if payload.description is not None:
        plan.description = payload.description.strip()
    if payload.start_at is not None:
        plan.start_at = payload.start_at
    if payload.end_at is not None:
        plan.end_at = payload.end_at
    if payload.hide_others_progress is not None:
        plan.hide_others_progress = payload.hide_others_progress
    if payload.status is not None:
        plan.status = payload.status

    if payload.list_ids is not None:
        valid_list_ids = await _validate_bindable_lists(db, plan.org_id, payload.list_ids)
        await db.execute(delete(PlanProblemList).where(PlanProblemList.plan_id == plan.id))
        for pos, lid in enumerate(valid_list_ids):
            db.add(PlanProblemList(plan_id=plan.id, list_id=lid, position=pos))

    if payload.include_all_members is True:
        plan.include_all_members = True
        await db.execute(delete(PlanMember).where(PlanMember.plan_id == plan.id))
    elif payload.user_ids is not None:
        if len(payload.user_ids) == 0 and payload.include_all_members is not False:
            plan.include_all_members = True
            await db.execute(delete(PlanMember).where(PlanMember.plan_id == plan.id))
        else:
            plan.include_all_members = False
            valid_user_ids = await _validate_org_users(db, plan.org_id, payload.user_ids)
            await db.execute(delete(PlanMember).where(PlanMember.plan_id == plan.id))
            for uid in valid_user_ids:
                db.add(PlanMember(plan_id=plan.id, user_id=uid))
    elif payload.include_all_members is False:
        plan.include_all_members = False

    plan.updated_at = utcnow()
    await db.commit()
    await db.refresh(plan)
    return await _build_plan_detail(db, plan)


@router.delete("/plans/{plan_id}")
async def delete_plan(
    plan_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool]:
    plan = await _get_plan_or_404(db, plan_id)
    await _require_plan_admin(db, current_user, plan)
    await db.delete(plan)
    await db.commit()
    return {"ok": True}


@router.get("/plans/{plan_id}/matrix", response_model=PlanMatrixResponse)
async def get_plan_matrix(
    plan_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PlanMatrixResponse:
    plan = await _get_plan_or_404(db, plan_id)
    is_admin = await _require_plan_viewer(db, current_user, plan)
    return await build_plan_matrix(db, plan=plan, viewer=current_user, is_admin_viewer=is_admin)


@router.get("/plans/{plan_id}/export")
async def export_plan(
    plan_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    format: str = Query(default="csv", pattern=r"^(csv|xlsx)$"),
    transpose: bool = Query(default=False),
) -> Response:
    plan = await _get_plan_or_404(db, plan_id)
    await _require_plan_admin(db, current_user, plan)
    matrix = await build_plan_matrix(db, plan=plan, viewer=current_user, is_admin_viewer=True)
    content, media_type, filename = export_plan_matrix(matrix, fmt=format, transpose=transpose)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/plans/{plan_id}/sync", response_model=SyncTriggerResponse)
async def trigger_plan_sync(
    plan_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> SyncTriggerResponse:
    plan = await _get_plan_or_404(db, plan_id)
    await _require_plan_admin(db, current_user, plan)
    stats = await sync_plan_members(
        db,
        plan_id=plan.id,
        session_factory=session_factory,
        adapter_factory=adapter_factory,
    )
    return SyncTriggerResponse(
        synced_users=stats.synced_users,
        synced_submissions=stats.synced_submissions,
        errors=stats.errors,
    )
