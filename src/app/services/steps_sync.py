from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import Problem, ProblemList, ProblemListItem

_CF_ID_RE = re.compile(r"^(\d+)([A-Za-z][A-Za-z0-9]*)$")

BUILTIN_STEP_ORDER: tuple[str, ...] = (
    "程序设计基础一",
    "程序设计基础二",
    "数据结构",
    "算法设计与分析上",
    "算法设计与分析下",
    "POJ初级",
    "POJ中级",
    "POJ高级",
)
_BUILTIN_ORDER_MAP: dict[str, int] = {name: idx for idx, name in enumerate(BUILTIN_STEP_ORDER)}


def builtin_step_sort_key(title: str, slug: str | None = None) -> tuple[int, str]:
    name = title.strip()
    if name in _BUILTIN_ORDER_MAP:
        return (_BUILTIN_ORDER_MAP[name], name)
    if slug and slug.startswith("steps/") and slug.endswith(".json"):
        stem = slug.removeprefix("steps/").removesuffix(".json")
        if stem in _BUILTIN_ORDER_MAP:
            return (_BUILTIN_ORDER_MAP[stem], stem)
    return (len(BUILTIN_STEP_ORDER), name)


@dataclass(frozen=True)
class NormalizedProblem:
    platform: str
    remote_problem_key: str
    source_label: str
    source_url: str


@dataclass
class StepsSyncSummary:
    lists_synced: int = 0
    problems_created: int = 0
    problems_existing: int = 0
    items_synced: int = 0
    duplicates_skipped: int = 0


def normalize_step_problem(source: str, problem_id: str | int) -> NormalizedProblem:
    raw_source = source.strip()
    lower_source = raw_source.lower()
    raw_pid = str(problem_id).strip()

    if lower_source in ("sdutoj", "sdut"):
        pid = str(int(raw_pid))
        return NormalizedProblem(
            platform="sdut",
            remote_problem_key=pid,
            source_label="SDUTOJ",
            source_url=f"https://oj.sdutacm.cn/onlinejudge3/problems/{pid}",
        )

    if lower_source == "openjudge":
        if ":" in raw_pid:
            group, pid = raw_pid.split(":", 1)
        else:
            group, pid = "practice", raw_pid
        return NormalizedProblem(
            platform="openjudge",
            remote_problem_key=f"{group}:{pid}",
            source_label="OpenJudge",
            source_url=f"http://bailian.openjudge.cn/{group}/{pid}/",
        )

    if lower_source in ("codeforces", "cf", "gym"):
        match = _CF_ID_RE.match(raw_pid)
        if not match:
            raise ValueError(f"Unsupported {raw_source} problem_id format: {raw_pid!r}")
        contest_id, index = match.group(1), match.group(2).upper()
        key = f"{contest_id}{index}"
        if lower_source == "gym" or int(contest_id) >= 100000:
            url = f"https://codeforces.com/gym/{contest_id}/problem/{index}"
            label = "Gym"
        else:
            url = f"https://codeforces.com/problemset/problem/{contest_id}/{index}"
            label = "Codeforces"
        return NormalizedProblem(
            platform="codeforces",
            remote_problem_key=key,
            source_label=label,
            source_url=url,
        )

    raise ValueError(f"Unsupported step problem source: {raw_source!r}")


async def sync_builtin_steps(db: AsyncSession, steps_dir: Path) -> StepsSyncSummary:
    """Idempotently import all JSON problem lists under steps_dir into the database."""
    summary = StepsSyncSummary()
    if not steps_dir.exists():
        return summary

    json_files = sorted(steps_dir.glob("*.json"), key=lambda p: builtin_step_sort_key(p.stem))
    if not json_files:
        return summary

    # Pre-load existing problems into a lookup map for fast idempotent upsert
    existing_problems = (await db.execute(select(Problem))).scalars().all()
    problem_map: dict[tuple[str, str], Problem] = {
        (p.platform, p.remote_problem_key): p for p in existing_problems
    }
    now = utcnow()

    for path in json_files:
        raw_items: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
        slug = f"steps/{path.name}"
        title = path.stem

        plist = (
            await db.execute(select(ProblemList).where(ProblemList.slug == slug))
        ).scalar_one_or_none()
        if plist is None:
            plist = ProblemList(
                org_id=None,
                slug=slug,
                title=title,
                description="",
                is_builtin=True,
                created_at=now,
                updated_at=now,
            )
            db.add(plist)
            await db.flush()
        else:
            plist.title = title
            plist.is_builtin = True
            plist.updated_at = now

        # Replace list items in deterministic file order (deduplicating intra-file repeats)
        await db.execute(delete(ProblemListItem).where(ProblemListItem.list_id == plist.id))

        seen_in_list: set[tuple[str, str]] = set()
        position = 0
        for item in raw_items:
            norm = normalize_step_problem(item["source"], item["problem_id"])
            pkey = (norm.platform, norm.remote_problem_key)
            if pkey in seen_in_list:
                summary.duplicates_skipped += 1
                continue
            seen_in_list.add(pkey)

            prob = problem_map.get(pkey)
            item_title = str(item.get("title") or norm.remote_problem_key).strip()
            if prob is None:
                prob = Problem(
                    platform=norm.platform,
                    remote_problem_key=norm.remote_problem_key,
                    source_label=norm.source_label,
                    title=item_title,
                    source_url=norm.source_url,
                    statement_status="pending",
                    created_at=now,
                    updated_at=now,
                )
                db.add(prob)
                await db.flush()
                problem_map[pkey] = prob
                summary.problems_created += 1
            else:
                summary.problems_existing += 1

            db.add(
                ProblemListItem(
                    list_id=plist.id,
                    problem_id=prob.id,
                    specialty=str(item.get("specialty") or "").strip(),
                    topic=str(item.get("topic") or "").strip(),
                    custom_title=item_title if item_title != prob.title else None,
                    position=position,
                )
            )
            position += 1
            summary.items_synced += 1

        summary.lists_synced += 1

    await db.commit()
    return summary
