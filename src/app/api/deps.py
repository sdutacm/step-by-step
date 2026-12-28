from __future__ import annotations

from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.errors import AppError
from app.core.logging import user_id_ctx
from app.core.security import decode_access_token
from app.db.models import Organization, OrgMembership, User
from app.db.session import get_db


async def get_current_user(
    db: Annotated[AsyncSession, Depends(get_db)],
    sbs_session: Annotated[str | None, Cookie(alias=settings.cookie_name)] = None,
) -> User:
    if not sbs_session:
        raise AppError(401, "UNAUTHENTICATED", "请先登录")

    user_id = decode_access_token(sbs_session)
    if user_id is None:
        raise AppError(401, "INVALID_SESSION", "登录状态已失效，请重新登录")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or user.status != "active":
        raise AppError(401, "INVALID_SESSION", "账号不可用或会话已失效")

    # Attach to the request's log context (access line + any later log in this request).
    user_id_ctx.set(user.id)
    return user


async def require_superadmin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not current_user.is_superadmin:
        raise AppError(403, "SUPERADMIN_REQUIRED", "需要超级管理员权限")
    return current_user


async def get_org_or_404(db: AsyncSession, org_id: int) -> Organization:
    org = (
        await db.execute(select(Organization).where(Organization.id == org_id))
    ).scalar_one_or_none()
    if org is None:
        raise AppError(404, "ORG_NOT_FOUND", "组织不存在")
    return org


async def get_active_membership(
    db: AsyncSession, org_id: int, user_id: int
) -> OrgMembership | None:
    return (
        await db.execute(
            select(OrgMembership).where(
                OrgMembership.org_id == org_id,
                OrgMembership.user_id == user_id,
                OrgMembership.status == "active",
            )
        )
    ).scalar_one_or_none()


async def require_org_member(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Organization:
    org = await get_org_or_404(db, org_id)
    if current_user.is_superadmin:
        return org
    if not org.is_active:
        raise AppError(403, "ORG_INACTIVE", "该组织已停用")
    membership = await get_active_membership(db, org_id, current_user.id)
    if membership is None:
        raise AppError(403, "ORG_ACCESS_DENIED", "你不是该组织的成员")
    return org


async def require_org_admin(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Organization:
    org = await get_org_or_404(db, org_id)
    if current_user.is_superadmin:
        return org
    if not org.is_active:
        raise AppError(403, "ORG_INACTIVE", "该组织已停用")
    membership = await get_active_membership(db, org_id, current_user.id)
    if membership is None or membership.role != "org_admin":
        raise AppError(403, "ORG_PERMISSION_DENIED", "需要该组织的管理员权限")
    return org
