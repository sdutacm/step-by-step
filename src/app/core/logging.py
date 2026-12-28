"""Central logging setup.

- ``log`` is the loguru logger for ``app`` code: ``from app.core.logging import log``.
- Third-party / ``remote`` stdlib logging is bridged into loguru by ``InterceptHandler``.
- ``request_id_ctx`` / ``user_id_ctx`` are attached to every record via a patcher, so
  stdlib records routed through the bridge carry them too.

``setup_logging()`` must be called explicitly (app factory, CLI scripts). Never configure
logging at import time: alembic and tests import ``app.config`` without side effects.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from pathlib import Path

from loguru import logger

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_ctx: ContextVar[int | None] = ContextVar("user_id", default=None)

# Plain text (no JSON), identical fields in both sinks so a line can be grepped across them.
_CONSOLE_FORMAT = (
    "<green>{time:HH:mm:ss.SSS}</green> | <level>{level: <7}</level> | "
    "<cyan>{extra[request_id]}</cyan> | <cyan>{extra[user_id]}</cyan> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
)
_FILE_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <7} | {extra[request_id]} | {extra[user_id]} | "
    "{name}:{function}:{line} - {message}"
)

# stdlib loggers that are too chatty at INFO; our own code logs the useful bits instead.
_QUIET_LOGGERS = ("httpx", "httpx2", "sqlalchemy.engine", "uvicorn.access")


class InterceptHandler(logging.Handler):
    """Route stdlib logging (uvicorn, sqlalchemy, remote.*, ...) into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        # Walk back to the frame that called ``logging`` so {name}/{line} point at real code.
        frame, depth = sys._getframe(6), 6
        while frame is not None and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        log.opt(depth=depth, exception=record.exc_info).log(
            level, f"[{record.name}] {record.getMessage()}"
        )


def _attach_context(record: dict) -> dict:
    record["extra"].setdefault("request_id", request_id_ctx.get() or "-")
    record["extra"].setdefault("user_id", user_id_ctx.get() or "-")
    return record


log = logger.patch(_attach_context)


def setup_logging(
    *,
    level: str = "INFO",
    log_dir: Path | None = None,
    retention_days: int = 30,
    diagnose: bool = False,
) -> None:
    """Configure sinks and bridge stdlib logging. Safe to call more than once."""
    logger.remove()
    common = {"level": level, "backtrace": True, "diagnose": diagnose, "enqueue": True}
    logger.add(sys.stderr, format=_CONSOLE_FORMAT, colorize=True, **common)
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            log_dir / "sbs.log",
            format=_FILE_FORMAT,
            rotation="00:00",  # daily, so retention can be expressed in days
            retention=f"{retention_days} days",
            compression="zip",
            **common,
        )

    logging.root.handlers = [InterceptHandler()]
    logging.root.setLevel(level.upper())
    # uvicorn pre-configures its loggers with propagate=False and their own handlers;
    # re-parent everything so the bridge sees them.
    for name in list(logging.root.manager.loggerDict):
        std_logger = logging.getLogger(name)
        std_logger.handlers = []
        std_logger.propagate = True
    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
