from __future__ import annotations

from pydantic import BaseModel, Field


class PlatformConfig(BaseModel):
    """Per-platform network, concurrency, and retry configuration."""

    proxy: str | None = None
    timeout: float = Field(default=30.0, gt=0)
    user_agent: str | None = None
    max_concurrency: int = Field(default=2, ge=1)
    min_interval_sec: float = Field(default=0.5, ge=0.0)
    max_retries: int = Field(default=2, ge=0)
    retry_base_delay: float = Field(default=0.5, ge=0.0)
    retry_max_delay: float = Field(default=8.0, ge=0.0)
