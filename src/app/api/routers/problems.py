from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_user
from app.api.schemas.problems import (
    LanguageOptionSchema,
    ProblemDetailResponse,
    ProblemStatementSchema,
    SampleCaseSchema,
)
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import OrgMembership, Problem, User
from app.db.session import async_session_factory, get_db
from app.services.problem_statement import fetch_and_cache_statement
from app.services.remote_factory import (
    AdapterFactory,
    default_adapter_factory,
    problem_to_ref,
)
from app.services.steps_sync import normalize_step_problem
from remote.exceptions import RemoteError
from remote.models import Capability, Platform
from remote.registry import default_registry

router = APIRouter(prefix="/problems", tags=["problems"])


def get_adapter_factory() -> AdapterFactory:
    return default_adapter_factory


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_session_factory


def _problem_to_response(prob: Problem) -> ProblemDetailResponse:
    platform = Platform(prob.platform)
    adapter_cls = default_registry.get_class(platform)
    supports_direct = Capability.DIRECT_SUBMIT in adapter_cls.capabilities

    statement: ProblemStatementSchema | None = None
    if prob.statement_json:
        raw_samples = prob.statement_json.get("samples") or []
        statement = ProblemStatementSchema(
            description_html=str(prob.statement_json.get("description_html") or ""),
            input_html=str(prob.statement_json.get("input_html") or ""),
            output_html=str(prob.statement_json.get("output_html") or ""),
            samples=[
                SampleCaseSchema(
                    input=str(s.get("input") or ""),
                    output=str(s.get("output") or ""),
                )
                for s in raw_samples
                if isinstance(s, dict)
            ],
            hint_html=str(prob.statement_json.get("hint_html") or ""),
        )

    return ProblemDetailResponse(
        id=prob.id,
        platform=prob.platform,
        source_label=prob.source_label,
        remote_problem_key=prob.remote_problem_key,
        title=prob.title,
        source_url=prob.source_url,
        supports_direct_submit=supports_direct,
        time_limit_ms=prob.time_limit_ms,
        memory_limit_kb=prob.memory_limit_kb,
        statement_status=prob.statement_status,
        statement_error=prob.statement_error,
        statement_fetched_at=prob.statement_fetched_at,
        statement=statement,
    )


@router.get("/by-key/{source}/{remote_id:path}", response_model=ProblemDetailResponse)
async def get_or_create_problem_by_key(
    source: str,
    remote_id: str,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    auto_fetch: bool = Query(default=True),
) -> ProblemDetailResponse:
    try:
        norm = normalize_step_problem(source, remote_id)
    except ValueError as exc:
        raise AppError(400, "INVALID_PROBLEM_KEY", f"无法识别的题目编号：{exc}") from exc

    prob = (
        await db.execute(
            select(Problem).where(
                Problem.platform == norm.platform,
                Problem.remote_problem_key == norm.remote_problem_key,
            )
        )
    ).scalar_one_or_none()

    if prob is None:
        now = utcnow()
        fallback_title = f"{norm.source_label} {remote_id.strip()}"
        prob = Problem(
            platform=norm.platform,
            remote_problem_key=norm.remote_problem_key,
            source_label=norm.source_label,
            title=fallback_title,
            source_url=norm.source_url,
            statement_status="pending",
            created_at=now,
            updated_at=now,
        )
        db.add(prob)
        await db.commit()
        await db.refresh(prob)

    if auto_fetch and prob.statement_status == "pending":
        prob = await fetch_and_cache_statement(
            db,
            prob,
            session_factory=session_factory,
            adapter_factory=adapter_factory,
        )

    return _problem_to_response(prob)


@router.get("/{problem_id}", response_model=ProblemDetailResponse)
async def get_problem(
    problem_id: int,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    auto_fetch: bool = Query(default=True),
) -> ProblemDetailResponse:
    prob = (await db.execute(select(Problem).where(Problem.id == problem_id))).scalar_one_or_none()
    if prob is None:
        raise AppError(404, "PROBLEM_NOT_FOUND", "题目不存在")

    if auto_fetch and prob.statement_status == "pending":
        prob = await fetch_and_cache_statement(
            db,
            prob,
            session_factory=session_factory,
            adapter_factory=adapter_factory,
        )

    return _problem_to_response(prob)


@router.post("/{problem_id}/refresh-statement", response_model=ProblemDetailResponse)
async def refresh_problem_statement(
    problem_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> ProblemDetailResponse:
    if not current_user.is_superadmin:
        is_any_org_admin = (
            await db.execute(
                select(OrgMembership.id).where(
                    OrgMembership.user_id == current_user.id,
                    OrgMembership.role == "org_admin",
                    OrgMembership.status == "active",
                )
            )
        ).first()
        if is_any_org_admin is None:
            raise AppError(403, "ADMIN_REQUIRED", "仅管理员可强制刷新题面缓存")

    prob = (await db.execute(select(Problem).where(Problem.id == problem_id))).scalar_one_or_none()
    if prob is None:
        raise AppError(404, "PROBLEM_NOT_FOUND", "题目不存在")

    prob = await fetch_and_cache_statement(
        db,
        prob,
        session_factory=session_factory,
        adapter_factory=adapter_factory,
    )
    return _problem_to_response(prob)


@router.get("/{problem_id}/languages", response_model=list[LanguageOptionSchema])
async def list_problem_languages(
    problem_id: int,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    adapter_factory: Annotated[AdapterFactory, Depends(get_adapter_factory)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> list[LanguageOptionSchema]:
    prob = (await db.execute(select(Problem).where(Problem.id == problem_id))).scalar_one_or_none()
    if prob is None:
        raise AppError(404, "PROBLEM_NOT_FOUND", "题目不存在")

    platform = Platform(prob.platform)
    ref = problem_to_ref(prob.platform, prob.remote_problem_key)
    adapter = adapter_factory(platform, session_factory)
    try:
        async with adapter:
            langs = await adapter.list_languages(problem=ref)
    except RemoteError as exc:
        raise AppError(502, "REMOTE_LANGUAGES_FAILED", f"获取编译语言列表失败：{exc}") from exc

    return [
        LanguageOptionSchema(id=lang.id, name=lang.name, compiler=lang.compiler) for lang in langs
    ]
