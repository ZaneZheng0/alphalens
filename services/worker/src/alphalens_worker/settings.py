"""Worker settings."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    """Runtime settings loaded from ALPHALENS_* environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="ALPHALENS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    worker_poll_interval_seconds: float = 30.0


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()
