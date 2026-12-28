from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProblemListCreateRequest(BaseModel):
    org_id: int | None = None
    title: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)


class ProblemListUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)


class ProblemListCloneRequest(BaseModel):
    target_org_id: int
    title: str | None = Field(default=None, min_length=1, max_length=128)


class ProblemListItemInput(BaseModel):
    source: str = Field(min_length=1, max_length=32)
    problem_id: str = Field(min_length=1, max_length=128)
    title: str = Field(default="", max_length=256)
    specialty: str = Field(default="", max_length=128)
    topic: str = Field(default="", max_length=128)


class ProblemListItemsReplaceRequest(BaseModel):
    items: list[ProblemListItemInput]


class ProblemListSummaryResponse(BaseModel):
    id: int
    org_id: int | None
    slug: str | None
    title: str
    description: str
    is_builtin: bool
    cloned_from_id: int | None
    item_count: int
    updated_at: datetime


class ProblemListItemResponse(BaseModel):
    id: int
    problem_id: int
    platform: str
    source_label: str
    remote_problem_key: str
    title: str
    source_url: str
    specialty: str
    topic: str
    position: int


class ProblemListDetailResponse(BaseModel):
    id: int
    org_id: int | None
    slug: str | None
    title: str
    description: str
    is_builtin: bool
    cloned_from_id: int | None
    updated_at: datetime
    items: list[ProblemListItemResponse]
