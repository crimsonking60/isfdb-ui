"""Database engine and small query helpers. All access is read-only SELECTs."""

from functools import lru_cache
from typing import Any

from sqlalchemy import URL, Engine, create_engine, event, text

from .config import get_settings


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    url = URL.create(
        "mysql+pymysql",
        username=s.db_user,
        password=s.db_password,
        host=s.db_host,
        port=s.db_port,
        database=s.db_name,
        query={"charset": "utf8mb4"},
    )
    engine = create_engine(url, pool_size=5, max_overflow=5, pool_recycle=3600, pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        with dbapi_conn.cursor() as cur:
            # Abort runaway queries; MariaDB counts this in seconds.
            cur.execute("SET SESSION max_statement_time = %s", (s.query_timeout,))
            cur.execute("SET SESSION TRANSACTION READ ONLY")

    return engine


def fetch_all(sql: str, **params: Any) -> list[dict[str, Any]]:
    with get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), params).mappings()]


def fetch_one(sql: str, **params: Any) -> dict[str, Any] | None:
    rows = fetch_all(sql, **params)
    return rows[0] if rows else None


def fetch_value(sql: str, **params: Any) -> Any:
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params).scalar()
