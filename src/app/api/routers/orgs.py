from __future__ import annotations

import secrets
import string
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_active_membership,
    get_current_user,
    require_org_admin,
    require_org_member,
    require_superadmin,
)
from app.api.schemas.orgs import (
    ImportCommitRequest,
    ImportCommitResponse,
    ImportPreviewResponse,
    InviteCreateRequest,
    InviteJoinRequest,
    InviteJoinResponse,
    InviteResponse,
    InviteUpdateRequest,
    MemberPlatformBinding,
    OrgCreateRequest,
    OrgListResponse,
    OrgMemberAddRequest,
    OrgMemberListResponse,
    OrgMemberResponse,
    OrgMemberUpdateRequest,
    OrgResponse,
    OrgUpdateRequest,
)
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import (
    Organization,
    OrgInvite,
    OrgMembership,
    Plan,
    PlanMember,
    ProblemList,
    RemoteSession,
    User,
)
from app.db.session import get_db
from app.services.import_users import commit_member_import, preview_member_import

router = APIRouter(tags=["organizations"])
_RESERVED_ORG_SLUGS = frozenset({"personal"})

_INVITE_ALPHABET = string.ascii_uppercase + string.digits


def _generate_invite_code(length: int = 8) -> str:
    return "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(length))


async def _org_to_response(
    db: AsyncSession, org: Organization, my_role: str | None = None
) -> OrgResponse:
    member_count = (
        await db.execute(
            select(func.count(OrgMembership.id)).where(
                OrgMembership.org_id == org.id,
                OrgMembership.status == "active",
            )
        )
    ).scalar_one()
    plan_count = (
        await db.execute(select(func.count(Plan.id)).where(Plan.org_id == org.id))
    ).scalar_one()
    list_count = (
        await db.execute(select(func.count(ProblemList.id)).where(ProblemList.org_id == org.id))
    ).scalar_one()
    return OrgResponse(
        id=org.id,
        slug=org.slug,
        name=org.name,
        description=org.description,
        is_active=org.is_active,
        member_count=member_count,
        plan_count=plan_count,
        list_count=list_count,
        my_role=my_role,
        created_at=org.created_at,
    )


@router.get("/orgs", response_model=OrgListResponse)
async def list_orgs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
) -> OrgListResponse:
    if current_user.is_superadmin:
        total = (
            await db.execute(select(func.count(Organization.id)))
        ).scalar_one()
        orgs = (
            await db.execute(
                select(Organization)
                .order_by(Organization.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()
        memberships = (
            await db.execute(
                select(OrgMembership).where(
                    OrgMembership.user_id == current_user.id,
                    OrgMembership.status == "active",
                )
            )
        ).scalars().all()
        role_map = {m.org_id: m.role for m in memberships}
        items = [
            await _org_to_response(db, org, role_map.get(org.id, "superadmin"))
            for org in orgs
        ]
        return OrgListResponse(items=items, total=total, page=page, page_size=page_size)

    base_stmt = (
        select(Organization, OrgMembership)
        .join(OrgMembership, OrgMembership.org_id == Organization.id)
        .where(
            OrgMembership.user_id == current_user.id,
            OrgMembership.status == "active",
            Organization.is_active.is_(True),
        )
    )
    total = (
        await db.execute(select(func.count()).select_from(base_stmt.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            base_stmt.order_by(Organization.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [await _org_to_response(db, org, mem.role) for org, mem in rows]
    return OrgListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/orgs", response_model=OrgResponse, status_code=201)
async def create_org(
    payload: OrgCreateRequest,
    current_user: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrgResponse:
    if payload.slug.strip().lower() in _RESERVED_ORG_SLUGS:
        raise AppError(400, "ORG_SLUG_RESERVED", f"组织标识 '{payload.slug}' 为系统保留字段")

    existing = (
        await db.execute(select(Organization).where(Organization.slug == payload.slug))
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(409, "ORG_SLUG_EXISTS", f"组织标识 '{payload.slug}' 已存在")

    org = Organization(
        slug=payload.slug,
        name=payload.name.strip(),
        description=payload.description.strip(),
        created_by=current_user.id,
    )
    db.add(org)
    await db.commit()
    await db.refresh(org)
    return await _org_to_response(db, org, "superadmin")


@router.get("/orgs/{org_id}", response_model=OrgResponse)
async def get_org(
    org: Annotated[Organization, Depends(require_org_member)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrgResponse:
    mem = await get_active_membership(db, org.id, current_user.id)
    role = mem.role if mem else ("superadmin" if current_user.is_superadmin else None)
    return await _org_to_response(db, org, role)


@router.patch("/orgs/{org_id}", response_model=OrgResponse)
async def update_org(
    payload: OrgUpdateRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrgResponse:
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.description is not None:
        org.description = payload.description.strip()
    if payload.is_active is not None:
        if not current_user.is_superadmin:
            raise AppError(403, "SUPERADMIN_REQUIRED", "仅超级管理员可启停组织")
        org.is_active = payload.is_active
    org.updated_at = utcnow()
    await db.commit()
    await db.refresh(org)
    mem = await get_active_membership(db, org.id, current_user.id)
    return await _org_to_response(
        db, org, mem.role if mem else ("superadmin" if current_user.is_superadmin else None)
    )


@router.delete("/orgs/{org_id}")
async def delete_org(
    org_id: int,
    _admin: Annotated[User, Depends(require_superadmin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool]:
    org = (
        await db.execute(select(Organization).where(Organization.id == org_id))
    ).scalar_one_or_none()
    if org is None:
        raise AppError(404, "ORG_NOT_FOUND", "组织不存在")
    await db.delete(org)
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------


@router.get("/orgs/{org_id}/members", response_model=OrgMemberListResponse)
async def list_org_members(
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
) -> OrgMemberListResponse:
    base_stmt = (
        select(OrgMembership, User)
        .join(User, User.id == OrgMembership.user_id)
        .where(OrgMembership.org_id == org.id)
    )
    if status:
        base_stmt = base_stmt.where(OrgMembership.status == status)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                User.sdut_username.ilike(q),
                User.nickname.ilike(q),
                OrgMembership.display_name.ilike(q),
                OrgMembership.student_id.ilike(q),
            )
        )

    total = (
        await db.execute(select(func.count()).select_from(base_stmt.subquery()))
    ).scalar_one()

    rows = (
        await db.execute(
            base_stmt.order_by(OrgMembership.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    user_ids = [u.id for _, u in rows]
    bindings_by_user: dict[int, list[MemberPlatformBinding]] = {uid: [] for uid in user_ids}
    if user_ids:
        sess_rows = (
            await db.execute(
                select(RemoteSession)
                .where(RemoteSession.user_id.in_(user_ids))
                .order_by(RemoteSession.platform.asc())
            )
        ).scalars().all()
        for s in sess_rows:
            bindings_by_user[s.user_id].append(
                MemberPlatformBinding(platform=s.platform, handle=s.handle, is_valid=s.is_valid)
            )

    items = [
        OrgMemberResponse(
            user_id=user.id,
            sdut_username=user.sdut_username,
            nickname=user.nickname,
            user_status=user.status,
            role=mem.role,
            status=mem.status,
            display_name=mem.display_name,
            student_id=mem.student_id,
            joined_at=mem.joined_at,
            bindings=bindings_by_user.get(user.id, []),
        )
        for mem, user in rows
    ]
    return OrgMemberListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/orgs/{org_id}/members", response_model=OrgMemberResponse, status_code=201)
async def add_org_member(
    payload: OrgMemberAddRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrgMemberResponse:
    username = payload.sdut_username.strip()
    if not username:
        raise AppError(400, "INVALID_USERNAME", "请输入有效的 SDUTOJ 用户名")

    now = utcnow()
    user = (
        await db.execute(select(User).where(User.sdut_username == username))
    ).scalar_one_or_none()
    if user is None:
        user = User(
            sdut_username=username,
            nickname=payload.display_name.strip(),
            status="placeholder",
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        await db.flush()

    mem = (
        await db.execute(
            select(OrgMembership).where(
                OrgMembership.org_id == org.id,
                OrgMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        mem = OrgMembership(
            org_id=org.id,
            user_id=user.id,
            role=payload.role,
            status="active",
            display_name=payload.display_name.strip(),
            student_id=payload.student_id.strip(),
            joined_at=now,
            created_at=now,
        )
        db.add(mem)
    else:
        mem.role = payload.role
        mem.status = "active"
        if payload.display_name.strip():
            mem.display_name = payload.display_name.strip()
        if payload.student_id.strip():
            mem.student_id = payload.student_id.strip()

    await db.commit()
    await db.refresh(mem)

    sess_rows = (
        await db.execute(
            select(RemoteSession)
            .where(RemoteSession.user_id == user.id)
            .order_by(RemoteSession.platform.asc())
        )
    ).scalars().all()
    bindings = [
        MemberPlatformBinding(platform=s.platform, handle=s.handle, is_valid=s.is_valid)
        for s in sess_rows
    ]
    return OrgMemberResponse(
        user_id=user.id,
        sdut_username=user.sdut_username,
        nickname=user.nickname,
        user_status=user.status,
        role=mem.role,
        status=mem.status,
        display_name=mem.display_name,
        student_id=mem.student_id,
        joined_at=mem.joined_at,
        bindings=bindings,
    )


@router.patch("/orgs/{org_id}/members/{user_id}", response_model=OrgMemberResponse)
async def update_org_member(
    user_id: int,
    payload: OrgMemberUpdateRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrgMemberResponse:
    row = (
        await db.execute(
            select(OrgMembership, User)
            .join(User, User.id == OrgMembership.user_id)
            .where(OrgMembership.org_id == org.id, OrgMembership.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "该用户不在此组织中")

    mem, user = row
    if payload.role is not None:
        mem.role = payload.role
    if payload.status is not None:
        mem.status = payload.status
    if payload.display_name is not None:
        mem.display_name = payload.display_name.strip()
    if payload.student_id is not None:
        mem.student_id = payload.student_id.strip()

    await db.commit()
    await db.refresh(mem)

    sess_rows = (
        await db.execute(
            select(RemoteSession)
            .where(RemoteSession.user_id == user.id)
            .order_by(RemoteSession.platform.asc())
        )
    ).scalars().all()
    bindings = [
        MemberPlatformBinding(platform=s.platform, handle=s.handle, is_valid=s.is_valid)
        for s in sess_rows
    ]
    return OrgMemberResponse(
        user_id=user.id,
        sdut_username=user.sdut_username,
        nickname=user.nickname,
        user_status=user.status,
        role=mem.role,
        status=mem.status,
        display_name=mem.display_name,
        student_id=mem.student_id,
        joined_at=mem.joined_at,
        bindings=bindings,
    )


@router.delete("/orgs/{org_id}/members/{user_id}")
async def remove_org_member(
    user_id: int,
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool]:
    mem = (
        await db.execute(
            select(OrgMembership).where(
                OrgMembership.org_id == org.id,
                OrgMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "该用户不在此组织中")

    # Also remove user from all plans belonging to this org
    org_plan_ids = (
        await db.execute(select(Plan.id).where(Plan.org_id == org.id))
    ).scalars().all()
    if org_plan_ids:
        await db.execute(
            delete(PlanMember).where(
                PlanMember.plan_id.in_(org_plan_ids),
                PlanMember.user_id == user_id,
            )
        )

    await db.delete(mem)
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Invites
# ---------------------------------------------------------------------------


@router.get("/orgs/{org_id}/invites", response_model=list[InviteResponse])
async def list_org_invites(
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[InviteResponse]:
    invites = (
        await db.execute(
            select(OrgInvite)
            .where(OrgInvite.org_id == org.id)
            .order_by(OrgInvite.created_at.desc())
        )
    ).scalars().all()
    return [
        InviteResponse(
            id=inv.id,
            org_id=inv.org_id,
            code=inv.code,
            require_approval=inv.require_approval,
            max_uses=inv.max_uses,
            used_count=inv.used_count,
            expires_at=inv.expires_at,
            is_enabled=inv.is_enabled,
            created_at=inv.created_at,
        )
        for inv in invites
    ]


@router.post("/orgs/{org_id}/invites", response_model=InviteResponse, status_code=201)
async def create_org_invite(
    payload: InviteCreateRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InviteResponse:
    code = _generate_invite_code()
    invite = OrgInvite(
        org_id=org.id,
        code=code,
        require_approval=payload.require_approval,
        max_uses=payload.max_uses,
        expires_at=payload.expires_at,
        is_enabled=True,
        created_by=current_user.id,
    )
    db.add(invite)
    await db.commit()
    await db.refresh(invite)
    return InviteResponse(
        id=invite.id,
        org_id=invite.org_id,
        code=invite.code,
        require_approval=invite.require_approval,
        max_uses=invite.max_uses,
        used_count=invite.used_count,
        expires_at=invite.expires_at,
        is_enabled=invite.is_enabled,
        created_at=invite.created_at,
    )


@router.patch("/orgs/{org_id}/invites/{invite_id}", response_model=InviteResponse)
async def update_org_invite(
    invite_id: int,
    payload: InviteUpdateRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InviteResponse:
    invite = (
        await db.execute(
            select(OrgInvite).where(OrgInvite.id == invite_id, OrgInvite.org_id == org.id)
        )
    ).scalar_one_or_none()
    if invite is None:
        raise AppError(404, "INVITE_NOT_FOUND", "邀请码不存在")

    if payload.is_enabled is not None:
        invite.is_enabled = payload.is_enabled
    if payload.require_approval is not None:
        invite.require_approval = payload.require_approval
    if payload.max_uses is not None:
        invite.max_uses = payload.max_uses
    if payload.expires_at is not None:
        invite.expires_at = payload.expires_at

    await db.commit()
    await db.refresh(invite)
    return InviteResponse(
        id=invite.id,
        org_id=invite.org_id,
        code=invite.code,
        require_approval=invite.require_approval,
        max_uses=invite.max_uses,
        used_count=invite.used_count,
        expires_at=invite.expires_at,
        is_enabled=invite.is_enabled,
        created_at=invite.created_at,
    )


@router.post("/invites/{code}/join", response_model=InviteJoinResponse)
async def join_via_invite(
    code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: InviteJoinRequest | None = None,
) -> InviteJoinResponse:
    normalized_code = code.strip().upper()
    row = (
        await db.execute(
            select(OrgInvite, Organization)
            .join(Organization, Organization.id == OrgInvite.org_id)
            .where(OrgInvite.code == normalized_code)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "INVITE_NOT_FOUND", "邀请码不存在")

    invite, org = row
    now = utcnow()
    if not org.is_active:
        raise AppError(400, "ORG_INACTIVE", "该组织已停用")
    if not invite.is_enabled:
        raise AppError(400, "INVITE_DISABLED", "该邀请码已停用")
    if invite.expires_at is not None:
        exp = invite.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=now.tzinfo)
        if exp <= now:
            raise AppError(400, "INVITE_EXPIRED", "该邀请码已过期")
    if invite.max_uses is not None and invite.used_count >= invite.max_uses:
        raise AppError(400, "INVITE_EXHAUSTED", "该邀请码已达到最大使用次数")

    existing = (
        await db.execute(
            select(OrgMembership).where(
                OrgMembership.org_id == org.id,
                OrgMembership.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.status == "active":
            raise AppError(409, "ALREADY_ORG_MEMBER", "你已经是该组织成员")
        if existing.status == "pending":
            raise AppError(409, "JOIN_ALREADY_PENDING", "你的加入申请正在等待审批")
        # Re-apply if previously rejected
        existing.status = "pending" if invite.require_approval else "active"
        if payload:
            if payload.display_name:
                existing.display_name = payload.display_name.strip()
            if payload.student_id:
                existing.student_id = payload.student_id.strip()
        existing.joined_at = now
        invite.used_count += 1
        await db.commit()
        return InviteJoinResponse(
            org_id=org.id,
            org_slug=org.slug,
            org_name=org.name,
            membership_status=existing.status,
        )

    mem_status = "pending" if invite.require_approval else "active"
    db.add(
        OrgMembership(
            org_id=org.id,
            user_id=current_user.id,
            role="member",
            status=mem_status,
            display_name=(payload.display_name.strip() if payload else ""),
            student_id=(payload.student_id.strip() if payload else ""),
            joined_at=now,
            created_at=now,
        )
    )
    invite.used_count += 1
    await db.commit()
    return InviteJoinResponse(
        org_id=org.id,
        org_slug=org.slug,
        org_name=org.name,
        membership_status=mem_status,
    )


# ---------------------------------------------------------------------------
# Batch Import
# ---------------------------------------------------------------------------


@router.post("/orgs/{org_id}/members/import/preview", response_model=ImportPreviewResponse)
async def import_members_preview(
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File()],
) -> ImportPreviewResponse:
    content = await file.read()
    return await preview_member_import(
        db,
        org_id=org.id,
        filename=file.filename or "import.csv",
        content=content,
    )


@router.post("/orgs/{org_id}/members/import/commit", response_model=ImportCommitResponse)
async def import_members_commit(
    payload: ImportCommitRequest,
    org: Annotated[Organization, Depends(require_org_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ImportCommitResponse:
    return await commit_member_import(
        db,
        org_id=org.id,
        preview_token=payload.preview_token,
        include_existing=payload.include_existing,
    )
