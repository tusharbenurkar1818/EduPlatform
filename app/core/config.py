"""Application configuration loaded from environment variables."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings.

    All configuration is sourced from environment variables / .env file.
    No secrets are hardcoded anywhere in the codebase.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "EduPlatform API"
    environment: str = "development"
    debug: bool = True

    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    session_cache_ttl_seconds: int = 60
    evaluation_queue_name: str = "evaluation_queue"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (loaded once per process)."""
    return Settings()
