"""How fresh the local database is.

Two separate signals:
- imported_at: when the import job last wrote to the database, from the table
  timestamps MariaDB keeps (the weekly import recreates the tables).
- data_as_of: the newest edit recorded inside the data itself, i.e. roughly when
  the ISFDB backup that was imported was taken.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import get_settings
from ..db import fetch_one, fetch_value

_CACHE_SECONDS = 600
_cache: tuple[float, dict[str, Any] | None] = (0.0, None)


def _imported_at() -> datetime | None:
    """Last write to any table, as an aware datetime.

    information_schema times are in the database server's time zone, which can
    differ from this machine's (e.g. a container on UTC), so convert via UTC.
    """
    row = fetch_one(
        """
        SELECT MAX(GREATEST(create_time, COALESCE(update_time, create_time))) AS last_write,
               TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), NOW()) AS utc_offset
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'
        """
    )
    if not row or row["last_write"] is None:
        return None
    utc = row["last_write"] - timedelta(seconds=row["utc_offset"] or 0)
    return utc.replace(tzinfo=timezone.utc).astimezone()


def _data_as_of() -> datetime | None:
    # Both columns are indexed, so these are instant. Verifications happen many
    # times a day on ISFDB, so the newest one dates the backup well.
    times = [
        fetch_value("SELECT MAX(ver_time) FROM verification"),
        fetch_value("SELECT MAX(ver_time) FROM primary_verifications"),
    ]
    times = [t for t in times if isinstance(t, datetime)]
    return max(times) if times else None


def get_status(now: datetime | None = None) -> dict[str, Any]:
    """Freshness info, cached for a few minutes. `stale` is True when the import is overdue."""
    global _cache
    stamp, cached = _cache
    if cached is None or time.monotonic() - stamp > _CACHE_SECONDS:
        cached = {"imported_at": _imported_at(), "data_as_of": _data_as_of()}
        _cache = (time.monotonic(), cached)

    now = now or datetime.now().astimezone()
    max_age = timedelta(days=get_settings().import_max_age_days)
    imported_at = cached["imported_at"]
    age = now - imported_at if imported_at else None
    return {
        **cached,
        # Calendar days, so an import last night reads as "yesterday".
        "import_age_days": (now.date() - imported_at.astimezone(now.tzinfo).date()).days if imported_at else None,
        "max_age_days": max_age.days,
        "stale": age is None or age > max_age,
    }
