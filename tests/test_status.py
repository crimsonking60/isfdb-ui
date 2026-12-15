from datetime import datetime, timedelta, timezone

from isfdb_ui.queries import status


def _with_cache(imported_at):
    status._cache = (float("inf"), {"imported_at": imported_at, "data_as_of": None})


def test_fresh_and_stale():
    now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    try:
        _with_cache(now - timedelta(days=2))
        s = status.get_status(now)
        assert not s["stale"] and s["import_age_days"] == 2

        _with_cache(now - timedelta(days=10))
        assert status.get_status(now)["stale"]

        _with_cache(None)
        assert status.get_status(now)["stale"]
    finally:
        status._cache = (0.0, None)
