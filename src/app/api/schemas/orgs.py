from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class OrgCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)


class OrgUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class OrgResponse(BaseModel):
    id: int
    slug: str
    name: str
    description: str
    is_active: bool
    member_count: int = 0
    plan_count: int = 0
    list_count: int = 0
    my_role: str | None = None
    created_at: datetime


class OrgListResponse(BaseModel):
    items: list[OrgResponse]
    total: int
    page: int
    page_size: int


class MemberPlatformBinding(BaseModel):
    platform: str
    handle: str | None
    is_valid: bool


class OrgMemberResponse(BaseModel):
    user_id: int
    sdut_username: str
    nickname: str
    user_status: str
    role: str
    status: str
    display_name: str
    student_id: str
    joined_at: datetime
    bindings: list[MemberPlatformBinding]


class OrgMemberListResponse(BaseModel):
    items: list[OrgMemberResponse]
    total: int
    page: int
    page_size: int


class OrgMemberAddRequest(BaseModel):
    sdut_username: str = Field(min_length=1, max_length=64)
    role: Literal["org_admin", "member"] = "member"
    display_name: str = Field(default="", max_length=64)
    student_id: str = Field(default="", max_length=64)


class OrgMemberUpdateRequest(BaseModel):
    role: Literal["org_admin", "member"] | None = None
    status: Literal["active", "rejected"] | None = None
    display_name: str | None = Field(default=None, max_length=64)
    student_id: str | None = Field(default=None, max_length=64)


class InviteCreateRequest(BaseModel):
    require_approval: bool = False
    max_uses: int | None = Field(default=None, ge=1)
    expires_at: datetime | None = None


class InviteUpdateRequest(BaseModel):
    is_enabled: bool | None = None
    require_approval: bool | None = None
    max_uses: int | None = Field(default=None, ge=1)
    expires_at: datetime | None = None


class InviteResponse(BaseModel):
    id: int
    org_id: int
    code: str
    require_approval: bool
    max_uses: int | None
    used_count: int
    expires_at: datetime | None
    is_enabled: bool
    created_at: datetime


class InviteJoinRequest(BaseModel):
    display_name: str = Field(default="", max_length=64)
    student_id: str = Field(default="", max_length=64)


class InviteJoinResponse(BaseModel):
    org_id: int
    org_slug: str
    org_name: str
    membership_status: str


class ImportRowPreview(BaseModel):
    row_number: int
    sdut_username: str
    display_name: str
    student_id: str
    reason: str | None = None


class ImportPreviewResponse(BaseModel):
    preview_token: str
    to_create: list[ImportRowPreview]
    to_link: list[ImportRowPreview]
    skipped: list[ImportRowPreview]


class ImportCommitRequest(BaseModel):
    preview_token: str
    include_existing: bool = True


class ImportCommitResponse(BaseModel):
    created_count: int
    linked_count: int
    skipped_count: int
