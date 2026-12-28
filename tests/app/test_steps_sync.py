from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Problem, ProblemList, ProblemListItem
from app.services.steps_sync import normalize_step_problem, sync_builtin_steps


def test_normalize_step_problem_variants() -> None:
    sdut = normalize_step_problem("SDUTOJ", "1110")
    assert sdut.platform == "sdut"
    assert sdut.remote_problem_key == "1110"
    assert sdut.source_url == "https://oj.sdutacm.cn/onlinejudge3/problems/1110"

    oj = normalize_step_problem("OpenJudge", "1753")
    assert oj.platform == "openjudge"
    assert oj.remote_problem_key == "practice:1753"
    assert oj.source_url == "http://bailian.openjudge.cn/practice/1753/"

    cf = normalize_step_problem("CodeForces", "2225d")
    assert cf.platform == "codeforces"
    assert cf.remote_problem_key == "2225D"
    assert cf.source_label == "CodeForces"
    assert cf.source_url == "https://codeforces.com/problemset/problem/2225/D"

    gym = normalize_step_problem("Gym", "100726J")
    assert gym.platform == "codeforces"
    assert gym.remote_problem_key == "100726J"
    assert gym.source_label == "Gym"
    assert gym.source_url == "https://codeforces.com/gym/100726/problem/J"


async def test_sync_builtin_steps_is_idempotent(db_session: AsyncSession) -> None:
    steps_dir = Path("steps")
    first = await sync_builtin_steps(db_session, steps_dir)
    assert first.lists_synced == 8
    assert first.problems_created > 700
    assert first.items_synced > 850
    assert first.duplicates_skipped > 0

    list_count = (await db_session.execute(select(func.count(ProblemList.id)))).scalar_one()
    prob_count = (await db_session.execute(select(func.count(Problem.id)))).scalar_one()
    item_count = (await db_session.execute(select(func.count(ProblemListItem.id)))).scalar_one()
    assert list_count == 8
    assert prob_count == first.problems_created
    assert item_count == first.items_synced

    # Second run must be completely idempotent
    second = await sync_builtin_steps(db_session, steps_dir)
    assert second.lists_synced == 8
    assert second.problems_created == 0
    assert second.items_synced == first.items_synced

    prob_count_after = (await db_session.execute(select(func.count(Problem.id)))).scalar_one()
    item_count_after = (
        await db_session.execute(select(func.count(ProblemListItem.id)))
    ).scalar_one()
    assert prob_count_after == prob_count
    assert item_count_after == item_count
