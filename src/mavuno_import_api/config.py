"""The service's own settings. Those of the registry route are in gen2/config.py."""
import os
from dataclasses import dataclass
from functools import lru_cache


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    log_level: str
    api_key: str
    database_url: str
    import_allow_updates: bool
    celery_broker_url: str
    celery_result_backend: str


@lru_cache
def get_settings() -> Settings:
    return Settings(
        host=os.getenv("MAVUNO_API_HOST", "0.0.0.0"),
        port=int(os.getenv("MAVUNO_API_PORT", "8010")),
        log_level=os.getenv("MAVUNO_API_LOG_LEVEL", "INFO"),
        api_key=os.getenv("MAVUNO_API_KEY", "").strip(),
        database_url=os.getenv("DATABASE_URL", ""),
        import_allow_updates=_env_bool("MAVUNO_IMPORT_ALLOW_UPDATES", True),
        celery_broker_url=os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0"),
        celery_result_backend=os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/1"),
    )
