from __future__ import annotations

import asyncio
import signal

from app.config import settings
from app.core.logging import log, setup_logging
from app.services.judge import recover_pending_submissions
from app.services.scheduler import worker_loop


async def _run() -> None:
    setup_logging(
        level=settings.log_level,
        log_dir=settings.log_dir if settings.log_file_enabled else None,
        retention_days=settings.log_retention_days,
        diagnose=settings.log_diagnose,
    )
    log.info("starting standalone crawler worker")
    await recover_pending_submissions()

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    task = asyncio.create_task(worker_loop(poll_seconds=settings.worker_poll_seconds))
    stopper = asyncio.create_task(stop_event.wait())
    try:
        await asyncio.wait({task, stopper}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if not stopper.done():
            stopper.cancel()
        log.info("standalone crawler worker stopped")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
