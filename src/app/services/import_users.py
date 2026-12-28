from __future__ import annotations

import csv
import io
import secrets
import time
from dataclasses import dataclass

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.orgs import (
    ImportCommitResponse,
    ImportPreviewResponse,
    ImportRowPreview,
)
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import OrgMembership, User

_PREVIEW_TTL_SECONDS = 1800  # 30 minutes


@dataclass
class _CachedPreview:
    org_id: int
    created_mono: float
    to_create: list[ImportRowPreview]
    to_link: list[ImportRowPreview]
    skipped: list[ImportRowPreview]


_PREVIEW_CACHE: dict[str, _CachedPreview] = {}


def _prune_expired_previews() -> None:
    now = time.monotonic()
    expired = [
        token
        for token, entry in _PREVIEW_CACHE.items()
        if now - entry.created_mono > _PREVIEW_TTL_SECONDS
    ]
    for token in expired:
        _PREVIEW_CACHE.pop(token, None)


def _normalize_header(raw: str) -> str:
    text = raw.strip().lower().replace(" ", "").replace("-", "_")
    aliases = {
        "sdut_username": "sdut_username",
        "username": "sdut_username",
        "用户名": "sdut_username",
        "sdut用户名": "sdut_username",
        "sdutoj用户名": "sdut_username",
        "real_name": "display_name",
        "display_name": "display_name",
        "name": "display_name",
        "姓名": "display_name",
        "备注名": "display_name",
        "student_id": "student_id",
        "学号": "student_id",
        "编号": "student_id",
    }
    return aliases.get(text, text)


def _parse_rows_from_bytes(filename: str, content: bytes) -> list[tuple[int, str, str, str]]:
    lower_name = filename.lower()
    raw_records: list[tuple[int, list[str]]] = []

    if lower_name.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        if ws is None:
            return []
        for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = ["" if c is None else str(c).strip() for c in row]
            if any(cells):
                raw_records.append((idx, cells))
        wb.close()
    elif lower_name.endswith(".csv") or lower_name.endswith(".txt"):
        decoded = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        for idx, row in enumerate(reader, start=1):
            cells = [c.strip() for c in row]
            if any(cells):
                raw_records.append((idx, cells))
    else:
        raise AppError(400, "UNSUPPORTED_FILE_TYPE", "仅支持 .csv 或 .xlsx 文件")

    if not raw_records:
        raise AppError(400, "EMPTY_IMPORT_FILE", "导入文件为空")

    first_row = raw_records[0][1]
    normalized_first = [_normalize_header(c) for c in first_row]
    has_header = "sdut_username" in normalized_first

    if has_header:
        col_map = {name: i for i, name in enumerate(normalized_first)}
        data_rows = raw_records[1:]
        u_idx = col_map["sdut_username"]
        n_idx = col_map.get("display_name")
        s_idx = col_map.get("student_id")
    else:
        data_rows = raw_records
        u_idx = 0
        n_idx = 1
        s_idx = 2

    parsed: list[tuple[int, str, str, str]] = []
    for row_num, cells in data_rows:
        username = cells[u_idx].strip() if u_idx < len(cells) else ""
        display_name = cells[n_idx].strip() if n_idx is not None and n_idx < len(cells) else ""
        student_id = cells[s_idx].strip() if s_idx is not None and s_idx < len(cells) else ""
        parsed.append((row_num, username, display_name, student_id))

    return parsed


async def preview_member_import(
    db: AsyncSession,
    *,
    org_id: int,
    filename: str,
    content: bytes,
) -> ImportPreviewResponse:
    _prune_expired_previews()
    rows = _parse_rows_from_bytes(filename, content)

    usernames = {u for _, u, _, _ in rows if u}
    existing_users_rows = (
        (await db.execute(select(User).where(User.sdut_username.in_(usernames)))).scalars().all()
        if usernames
        else []
    )
    users_by_name = {u.sdut_username: u for u in existing_users_rows}

    existing_member_user_ids: set[int] = set()
    if users_by_name:
        member_rows = (
            await db.execute(
                select(OrgMembership.user_id).where(
                    OrgMembership.org_id == org_id,
                    OrgMembership.user_id.in_([u.id for u in existing_users_rows]),
                )
            )
        ).scalars().all()
        existing_member_user_ids = set(member_rows)

    to_create: list[ImportRowPreview] = []
    to_link: list[ImportRowPreview] = []
    skipped: list[ImportRowPreview] = []
    seen_in_file: set[str] = set()

    for row_num, username, display_name, student_id in rows:
        if not username:
            skipped.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username="",
                    display_name=display_name,
                    student_id=student_id,
                    reason="缺少 SDUTOJ 用户名",
                )
            )
            continue
        if len(username) > 64:
            skipped.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username=username[:64],
                    display_name=display_name,
                    student_id=student_id,
                    reason="用户名长度超过 64 字符",
                )
            )
            continue
        if username in seen_in_file:
            skipped.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username=username,
                    display_name=display_name,
                    student_id=student_id,
                    reason="文件内重复用户名",
                )
            )
            continue
        seen_in_file.add(username)

        existing = users_by_name.get(username)
        if existing is None:
            to_create.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username=username,
                    display_name=display_name,
                    student_id=student_id,
                )
            )
        elif existing.id in existing_member_user_ids:
            skipped.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username=username,
                    display_name=display_name,
                    student_id=student_id,
                    reason="该用户已在当前组织中",
                )
            )
        else:
            to_link.append(
                ImportRowPreview(
                    row_number=row_num,
                    sdut_username=username,
                    display_name=display_name,
                    student_id=student_id,
                )
            )

    token = secrets.token_urlsafe(24)
    _PREVIEW_CACHE[token] = _CachedPreview(
        org_id=org_id,
        created_mono=time.monotonic(),
        to_create=to_create,
        to_link=to_link,
        skipped=skipped,
    )
    return ImportPreviewResponse(
        preview_token=token,
        to_create=to_create,
        to_link=to_link,
        skipped=skipped,
    )


async def commit_member_import(
    db: AsyncSession,
    *,
    org_id: int,
    preview_token: str,
    include_existing: bool,
) -> ImportCommitResponse:
    _prune_expired_previews()
    cached = _PREVIEW_CACHE.pop(preview_token, None)
    if cached is None or cached.org_id != org_id:
        raise AppError(400, "INVALID_PREVIEW_TOKEN", "导入预览已过期或无效，请重新上传文件")

    now = utcnow()
    created_count = 0
    linked_count = 0
    skipped_count = len(cached.skipped)

    # Create placeholder users & add to org
    for row in cached.to_create:
        existing = (
            await db.execute(select(User).where(User.sdut_username == row.sdut_username))
        ).scalar_one_or_none()
        if existing is None:
            user = User(
                sdut_username=row.sdut_username,
                nickname=row.display_name or "",
                status="placeholder",
                created_at=now,
                updated_at=now,
            )
            db.add(user)
            await db.flush()
            created_count += 1
        else:
            user = existing
            if not include_existing:
                skipped_count += 1
                continue
            linked_count += 1

        existing_mem = (
            await db.execute(
                select(OrgMembership).where(
                    OrgMembership.org_id == org_id,
                    OrgMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing_mem is None:
            db.add(
                OrgMembership(
                    org_id=org_id,
                    user_id=user.id,
                    role="member",
                    status="active",
                    display_name=row.display_name,
                    student_id=row.student_id,
                    joined_at=now,
                    created_at=now,
                )
            )

    # Link existing users if allowed
    if include_existing:
        for row in cached.to_link:
            user = (
                await db.execute(select(User).where(User.sdut_username == row.sdut_username))
            ).scalar_one_or_none()
            if user is None:
                skipped_count += 1
                continue
            existing_mem = (
                await db.execute(
                    select(OrgMembership).where(
                        OrgMembership.org_id == org_id,
                        OrgMembership.user_id == user.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_mem is not None:
                skipped_count += 1
                continue
            db.add(
                OrgMembership(
                    org_id=org_id,
                    user_id=user.id,
                    role="member",
                    status="active",
                    display_name=row.display_name,
                    student_id=row.student_id,
                    joined_at=now,
                    created_at=now,
                )
            )
            linked_count += 1
    else:
        skipped_count += len(cached.to_link)

    await db.commit()
    return ImportCommitResponse(
        created_count=created_count,
        linked_count=linked_count,
        skipped_count=skipped_count,
    )
