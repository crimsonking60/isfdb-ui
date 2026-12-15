"""Settings, read from environment variables (and a local .env file)."""

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    query_timeout: float
    import_max_age_days: int
    cors_origins: tuple[str, ...] = ()


@lru_cache
def get_settings() -> Settings:
    load_dotenv()
    return Settings(
        db_host=os.getenv("ISFDB_DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("ISFDB_DB_PORT", "3307")),
        db_user=os.getenv("ISFDB_DB_USER", "root"),
        db_password=os.getenv("ISFDB_DB_PASSWORD", ""),
        db_name=os.getenv("ISFDB_DB_NAME", "isfdb"),
        query_timeout=float(os.getenv("ISFDB_QUERY_TIMEOUT", "10")),
        import_max_age_days=int(os.getenv("ISFDB_IMPORT_MAX_AGE_DAYS", "8")),
        cors_origins=tuple(o.strip() for o in os.getenv("ISFDB_CORS_ORIGINS", "").split(",") if o.strip()),
    )
