from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DECIDE_",
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Decide FastAPI Backend"
    database_url: str = "sqlite:///./decide.db"
    db_auto_create: bool = True
    db_echo: bool = False

    # The header provider is for local development or a trusted proxy that strips
    # client-supplied identity headers. Never expose it directly to the Internet.
    auth_mode: str = "header"
    auth_header_name: str = "X-Trusted-OpenId"

    rate_limit_backend: str = "memory"
    rate_limit_count: int = 5
    rate_limit_window_ms: int = 10_000
    rate_limit_max_buckets: int = 4096
    redis_url: str = "redis://127.0.0.1:6379/0"

    content_safety_mode: str = "noop"
    scheduler_enabled: bool = True
    scheduler_timezone: str = "Asia/Shanghai"
    scheduler_token: str | None = None

    expire_batch_size: int = 100
    expire_max_rounds: int = 5
    reconcile_batch_size: int = 40
    scheduler_time_budget_ms: int = 2200

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite:")


@lru_cache
def get_settings() -> Settings:
    return Settings()
