from __future__ import annotations

import asyncio

from app.config import settings
from app.db.session import async_session_factory
from app.services.steps_sync import sync_builtin_steps


async def _run() -> None:
    async with async_session_factory() as db:
        summary = await sync_builtin_steps(db, settings.steps_dir)
    print(
        f"Synced {summary.lists_synced} lists, "
        f"{summary.items_synced} items "
        f"({summary.problems_created} new problems, "
        f"{summary.problems_existing} existing, "
        f"{summary.duplicates_skipped} duplicates skipped)."
    )


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
