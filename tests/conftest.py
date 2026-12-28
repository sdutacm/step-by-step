from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

import pytest
from loguru import logger

from app.core.logging import InterceptHandler


@pytest.fixture
def log_messages() -> Iterator[list[Any]]:
    """Capture every loguru record, including stdlib records bridged via InterceptHandler.

    Usage: ``[m for m in log_messages if m.record["level"].name == "WARNING"]``;
    ``str(m)`` is the formatted message, ``m.record["extra"]`` the bound context.
    (loguru 0.8 has no public ``Message`` type, hence ``Any``.)
    """
    sink: list[Any] = []
    logger.remove()  # drop the default stderr sink so test output stays clean
    handler_id = logger.add(sink.append, level="TRACE", format="{message}")
    root = logging.root
    prev_handlers, prev_level = root.handlers, root.level
    root.handlers = [InterceptHandler()]
    root.setLevel(logging.DEBUG)
    try:
        yield sink
    finally:
        root.handlers = prev_handlers
        root.setLevel(prev_level)
        logger.remove(handler_id)
