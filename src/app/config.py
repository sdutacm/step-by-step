from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+asyncpg://sbs:sbs@localhost:5432/step_by_step",
        alias="DATABASE_URL",
    )
    jwt_secret: str = Field(
        default="dev-insecure-jwt-secret-change-in-production",
        alias="JWT_SECRET",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=60 * 24 * 7, alias="JWT_EXPIRE_MINUTES")

    cookie_name: str = Field(default="sbs_session", alias="COOKIE_NAME")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: str = Field(default="lax", alias="COOKIE_SAMESITE")

    credential_encryption_key: str = Field(default="", alias="CREDENTIAL_ENCRYPTION_KEY")
    superadmin_usernames: str = Field(default="", alias="SUPERADMIN_USERNAMES")
    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")
    steps_dir: Path = Field(default=Path("steps"), alias="STEPS_DIR")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_file_enabled: bool = Field(default=True, alias="LOG_FILE_ENABLED")
    log_dir: Path = Field(default=Path("logs"), alias="LOG_DIR")
    log_retention_days: int = Field(default=30, alias="LOG_RETENTION_DAYS")
    # diagnose=True prints variable values in tracebacks; never enable where credentials are real.
    log_diagnose: bool = Field(default=False, alias="LOG_DIAGNOSE")

    # Background crawler worker settings (default: run standalone via `python -m app.worker`).
    embed_worker: bool = Field(default=False, alias="EMBED_WORKER")
    worker_poll_seconds: float = Field(default=5.0, alias="WORKER_POLL_SECONDS")
    sdut_crawler_username: str = Field(default="", alias="SDUT_CRAWLER_USERNAME")
    sdut_crawler_password: str = Field(default="", alias="SDUT_CRAWLER_PASSWORD")
    sdut_crawler_initial_limit: int = Field(default=2000, alias="SDUT_CRAWLER_INITIAL_LIMIT")

    @property
    def superadmin_username_set(self) -> set[str]:
        return {
            item.strip().lower()
            for item in self.superadmin_usernames.split(",")
            if item.strip()
        }

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
