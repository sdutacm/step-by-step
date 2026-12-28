from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routers.users import resolve_sdut_avatar_url
from app.api.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    OrgSummary,
    RemoteBindingSummary,
    UpdateProfileRequest,
)
from app.config import settings
from app.core.security import create_access_token
from app.db.base import utcnow
from app.db.models import Organization, OrgMembership, RemoteSession, User
from app.db.session import get_db
from app.services.auth import (
    SDUTAdapterFactory,
    authenticate_with_sdut,
    default_sdut_adapter_factory,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def get_sdut_adapter_factory() -> SDUTAdapterFactory:
    return default_sdut_adapter_factory


async def _build_current_user_response(db: AsyncSession, user: User) -> CurrentUserResponse:
    membership_rows = (
        await db.execute(
            select(OrgMembership, Organization)
            .join(Organization, Organization.id == OrgMembership.org_id)
            .where(OrgMembership.user_id == user.id, Organization.is_active.is_(True))
            .order_by(Organization.id.asc())
        )
    ).all()

    if user.is_superadmin:
        all_orgs = (
            await db.execute(
                select(Organization)
                .where(Organization.is_active.is_(True))
                .order_by(Organization.id.asc())
            )
        ).scalars().all()
        mem_by_org = {org.id: mem for mem, org in membership_rows}
        orgs = [
            OrgSummary(
                org_id=org.id,
                slug=org.slug,
                name=org.name,
                role=mem_by_org[org.id].role if org.id in mem_by_org else "superadmin",
                status="active",
                display_name=mem_by_org[org.id].display_name if org.id in mem_by_org else "",
                student_id=mem_by_org[org.id].student_id if org.id in mem_by_org else "",
            )
            for org in all_orgs
        ]
    else:
        orgs = [
            OrgSummary(
                org_id=org.id,
                slug=org.slug,
                name=org.name,
                role=membership.role,
                status=membership.status,
                display_name=membership.display_name,
                student_id=membership.student_id,
            )
            for membership, org in membership_rows
        ]

    binding_rows = (
        await db.execute(
            select(RemoteSession)
            .where(RemoteSession.user_id == user.id)
            .order_by(RemoteSession.platform.asc())
        )
    ).scalars().all()

    bindings = [
        RemoteBindingSummary(
            platform=row.platform,
            handle=row.handle,
            auth_mode=row.auth_mode,
            is_valid=row.is_valid,
            last_synced_at=row.last_synced_at,
        )
        for row in binding_rows
    ]

    return CurrentUserResponse(
        id=user.id,
        sdut_username=user.sdut_username,
        sdut_user_id=user.sdut_user_id,
        nickname=user.nickname,
        avatar_url=resolve_sdut_avatar_url(user.avatar_url),
        status=user.status,
        is_superadmin=user.is_superadmin,
        last_login_at=user.last_login_at,
        organizations=orgs,
        remote_bindings=bindings,
    )


@router.post("/login", response_model=CurrentUserResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[SDUTAdapterFactory, Depends(get_sdut_adapter_factory)],
) -> CurrentUserResponse:
    user = await authenticate_with_sdut(
        db,
        username=payload.username,
        password=payload.password,
        adapter_factory=adapter_factory,
    )
    token = create_access_token(user.id)
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )
    return await _build_current_user_response(db, user)


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CurrentUserResponse:
    return await _build_current_user_response(db, current_user)


@router.patch("/me", response_model=CurrentUserResponse)
async def update_me(
    payload: UpdateProfileRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CurrentUserResponse:
    current_user.nickname = payload.nickname.strip()
    current_user.updated_at = utcnow()
    await db.commit()
    await db.refresh(current_user)
    return await _build_current_user_response(db, current_user)
