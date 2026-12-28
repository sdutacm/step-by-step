from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.plans import (
    MatrixCell,
    MatrixMemberRow,
    MatrixPlanHeader,
    MatrixProblemColumn,
    PlanMatrixResponse,
)
from app.db.models import (
    OrgMembership,
    Plan,
    PlanMember,
    PlanProblemList,
    Problem,
    ProblemList,
    ProblemListItem,
    User,
    UserProblemProgress,
)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


async def build_plan_matrix(
    db: AsyncSession,
    *,
    plan: Plan,
    viewer: User,
    is_admin_viewer: bool,
) -> PlanMatrixResponse:
    # 1. Load ordered problems across bound problem lists (deduplicate by problem_id)
    prob_rows = (
        await db.execute(
            select(ProblemList, ProblemListItem, Problem)
            .join(PlanProblemList, PlanProblemList.list_id == ProblemList.id)
            .join(ProblemListItem, ProblemListItem.list_id == ProblemList.id)
            .join(Problem, Problem.id == ProblemListItem.problem_id)
            .where(PlanProblemList.plan_id == plan.id)
            .order_by(PlanProblemList.position.asc(), ProblemListItem.position.asc())
        )
    ).all()

    problems: list[MatrixProblemColumn] = []
    seen_problem_ids: set[int] = set()
    prob_index_by_id: dict[int, int] = {}
    for plist, item, prob in prob_rows:
        if prob.id in seen_problem_ids:
            continue
        seen_problem_ids.add(prob.id)
        prob_index_by_id[prob.id] = len(problems)
        problems.append(
            MatrixProblemColumn(
                problem_id=prob.id,
                list_id=plist.id,
                list_title=plist.title,
                specialty=item.specialty,
                topic=item.topic,
                platform=prob.platform,
                source_label=prob.source_label,
                remote_problem_key=prob.remote_problem_key,
                title=item.custom_title or prob.title,
                source_url=prob.source_url,
            )
        )

    # 2. Load all plan members (dynamic active org members when include_all_members=True)
    if plan.include_all_members:
        raw_members = (
            await db.execute(
                select(User, OrgMembership)
                .join(OrgMembership, OrgMembership.user_id == User.id)
                .where(
                    OrgMembership.org_id == plan.org_id,
                    OrgMembership.status == "active",
                )
                .order_by(OrgMembership.student_id.asc(), User.sdut_username.asc())
            )
        ).all()
        member_rows: list[tuple[User, OrgMembership | None]] = [
            (u, m) for u, m in raw_members
        ]
    else:
        raw_plan_members = (
            await db.execute(
                select(PlanMember, User, OrgMembership)
                .join(User, User.id == PlanMember.user_id)
                .outerjoin(
                    OrgMembership,
                    (OrgMembership.user_id == User.id) & (OrgMembership.org_id == plan.org_id),
                )
                .where(PlanMember.plan_id == plan.id)
                .order_by(OrgMembership.student_id.asc(), User.sdut_username.asc())
            )
        ).all()
        member_rows = [(u, m) for _, u, m in raw_plan_members]

    total_member_count = len(member_rows)
    all_user_ids = [u.id for u, _ in member_rows]
    problem_ids = list(seen_problem_ids)

    hide_others = plan.hide_others_progress and not is_admin_viewer
    visible_user_ids = {viewer.id} if hide_others else set(all_user_ids)

    members_by_id: dict[int, MatrixMemberRow] = {}
    for user, mem in member_rows:
        if user.id not in visible_user_ids:
            continue
        display_name = (
            (mem.display_name if mem and mem.display_name else "")
            or user.nickname
            or user.sdut_username
        )
        student_id = mem.student_id if mem else ""
        members_by_id[user.id] = MatrixMemberRow(
            user_id=user.id,
            sdut_username=user.sdut_username,
            display_name=display_name,
            student_id=student_id,
        )

    # 3. Query materialized progress in one batch
    cells: dict[str, MatrixCell] = {}
    end_at_utc = _as_utc(plan.end_at)

    if all_user_ids and problem_ids:
        prog_rows = (
            await db.execute(
                select(UserProblemProgress).where(
                    UserProblemProgress.user_id.in_(all_user_ids),
                    UserProblemProgress.problem_id.in_(problem_ids),
                )
            )
        ).scalars().all()

        for prog in prog_rows:
            p_col = problems[prob_index_by_id[prog.problem_id]]
            first_ac_utc = _as_utc(prog.first_ac_at)

            if prog.is_solved and first_ac_utc is not None:
                is_on_time = end_at_utc is None or first_ac_utc <= end_at_utc
                status = "ac_on_time" if is_on_time else "ac_late"
                p_col.solved_count += 1
                if is_on_time:
                    p_col.on_time_count += 1
                p_col.attempted_count += 1
            elif prog.attempt_count > 0:
                status = "attempted"
                p_col.attempted_count += 1
            else:
                continue

            if prog.user_id in visible_user_ids:
                m_row = members_by_id[prog.user_id]
                m_row.attempted_count += 1
                if status == "ac_on_time":
                    m_row.solved_count += 1
                    m_row.on_time_count += 1
                elif status == "ac_late":
                    m_row.solved_count += 1
                    m_row.late_count += 1
                cells[f"{prog.user_id}:{prog.problem_id}"] = MatrixCell(
                    status=status,  # type: ignore[arg-type]
                    attempts=prog.attempt_count,
                    first_ac_at=prog.first_ac_at,
                    last_verdict=prog.last_verdict,
                )

    # Sort members by solved_count DESC, on_time_count DESC, student_id ASC
    sorted_members = sorted(
        members_by_id.values(),
        key=lambda m: (-m.solved_count, -m.on_time_count, m.student_id, m.sdut_username),
    )

    return PlanMatrixResponse(
        plan=MatrixPlanHeader(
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
            total_member_count=total_member_count,
        ),
        problems=problems,
        members=sorted_members,
        cells=cells,
    )


def _cell_export_text(cell: MatrixCell | None) -> str:
    if cell is None:
        return ""
    if cell.status == "ac_on_time":
        return "AC" if cell.attempts <= 1 else f"AC({cell.attempts})"
    if cell.status == "ac_late":
        return "补题" if cell.attempts <= 1 else f"补题({cell.attempts})"
    return f"×({cell.attempts})"


def export_plan_matrix(
    matrix: PlanMatrixResponse,
    *,
    fmt: str = "csv",
    transpose: bool = False,
) -> tuple[bytes, str, str]:
    headers: list[str]
    rows: list[list[object]] = []

    if not transpose:
        headers = ["姓名", "学号", "SDUTOJ", "完成数", "按时数", "补题数"] + [
            f"[{p.source_label}] {p.remote_problem_key} {p.title}" for p in matrix.problems
        ]
        for m in matrix.members:
            row: list[object] = [
                m.display_name,
                m.student_id,
                m.sdut_username,
                m.solved_count,
                m.on_time_count,
                m.late_count,
            ]
            for p in matrix.problems:
                row.append(_cell_export_text(matrix.cells.get(f"{m.user_id}:{p.problem_id}")))
            rows.append(row)
        # Summary row
        total_m = max(1, matrix.plan.total_member_count)
        summary_row: list[object] = ["通过率汇总", "", "", "", "", ""] + [
            f"{p.solved_count}/{matrix.plan.total_member_count} "
            f"({round(p.solved_count * 100 / total_m)}%)"
            for p in matrix.problems
        ]
        rows.append(summary_row)
    else:
        headers = ["章节", "知识点", "平台", "题号", "标题", "通过人数"] + [
            f"{m.display_name} ({m.student_id or m.sdut_username})" for m in matrix.members
        ]
        for p in matrix.problems:
            row = [
                p.specialty,
                p.topic,
                p.source_label,
                p.remote_problem_key,
                p.title,
                p.solved_count,
            ]
            for m in matrix.members:
                row.append(_cell_export_text(matrix.cells.get(f"{m.user_id}:{p.problem_id}")))
            rows.append(row)

    safe_title = f"plan_{matrix.plan.id}_matrix"
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "进度矩阵"
        ws.append(headers)
        header_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        header_font = Font(bold=True)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for r in rows:
            ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{safe_title}.xlsx",
        )

    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow(headers)
    writer.writerows(rows)
    return (
        ("\ufeff" + sio.getvalue()).encode("utf-8"),
        "text/csv; charset=utf-8",
        f"{safe_title}.csv",
    )
