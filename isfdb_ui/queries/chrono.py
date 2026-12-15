"""Chronological browsing: decades -> years -> titles first published that year.

Only original titles are counted (title_parent = 0); translations and other
variants are listed under their original on the title page. Dates 0000 (unknown),
8888 (unpublished) and 9999 (forthcoming) are left out.
"""

import threading
from collections import defaultdict
from typing import Any

from ..db import fetch_all, fetch_value
from ..text import unescape
from .common import TITLE_COLUMNS, TITLE_TYPES, authors_for_titles, series_position, title_summary
from .status import get_status

_lock = threading.Lock()
_cache: dict[str, Any] = {"key": None, "data": None}


def year_counts() -> dict[int, int]:
    """{year: number of original titles}, cached until the next import."""
    key = get_status().get("imported_at")
    with _lock:
        if _cache["data"] is None or _cache["key"] != key:
            rows = fetch_all(
                """
                SELECT YEAR(title_copyright) AS y, COUNT(*) AS n
                FROM titles
                WHERE title_parent = 0 AND YEAR(title_copyright) BETWEEN 1 AND 2999
                GROUP BY y
                """
            )
            _cache.update(key=key, data={int(r["y"]): r["n"] for r in rows})
        return _cache["data"]


def decades() -> list[dict[str, Any]]:
    """[{decade, count, years}] in ascending order."""
    by_decade: dict[int, int] = defaultdict(int)
    for year, n in year_counts().items():
        by_decade[year // 10 * 10] += n
    return [{"decade": d, "count": by_decade[d]} for d in sorted(by_decade)]


def years_in_decade(decade: int) -> list[dict[str, Any]]:
    counts = year_counts()
    return [{"year": y, "count": counts.get(y, 0)} for y in range(decade, decade + 10)]


def _year_range(year: int) -> dict[str, str]:
    return {"start": f"{year:04d}-00-00", "end": f"{year:04d}-12-31"}


def type_counts(year: int) -> list[dict[str, Any]]:
    rows = fetch_all(
        """
        SELECT title_ttype, COUNT(*) AS n FROM titles
        WHERE title_copyright BETWEEN :start AND :end AND title_parent = 0
        GROUP BY title_ttype
        """,
        **_year_range(year),
    )
    counts = {r["title_ttype"]: r["n"] for r in rows}
    return [
        {"type": t, "label": plural, "count": counts[t]}
        for t, (_, plural) in TITLE_TYPES.items()
        if counts.get(t)
    ]


def titles_in_year(year: int, ttype: str, limit: int, offset: int) -> list[dict[str, Any]]:
    """Original titles of one type first published in `year`, by date then title.

    Titles with only a year (month 00) come last rather than first.
    """
    rows = fetch_all(
        f"""
        SELECT {TITLE_COLUMNS}, s.series_title
        FROM titles t LEFT JOIN series s ON s.series_id = t.series_id
        WHERE t.title_copyright BETWEEN :start AND :end AND t.title_parent = 0 AND t.title_ttype = :ttype
        ORDER BY MONTH(t.title_copyright) = 0, t.title_copyright, t.title_title, t.title_id
        LIMIT :limit OFFSET :offset
        """,
        ttype=ttype,
        limit=limit,
        offset=offset,
        **_year_range(year),
    )
    authors = authors_for_titles(r["title_id"] for r in rows)
    entries = []
    for r in rows:
        e = title_summary(r)
        date = r["title_copyright"] or "0000-00-00"
        e["month"] = date[5:7]
        e["day"] = int(date[8:10]) if date[8:10] not in ("", "00") else None
        e["authors"] = authors.get(r["title_id"], [])
        e["series"] = (
            {"id": r["series_id"], "name": unescape(r["series_title"]),
             "position": series_position(r["title_seriesnum"], r["title_seriesnum_2"])}
            if r["series_id"] and r["series_title"] is not None else None
        )
        entries.append(e)
    return entries


def count_titles(year: int, ttype: str) -> int:
    return fetch_value(
        """
        SELECT COUNT(*) FROM titles
        WHERE title_copyright BETWEEN :start AND :end AND title_parent = 0 AND title_ttype = :ttype
        """,
        ttype=ttype,
        **_year_range(year),
    ) or 0
