"""Database statistics for the /stats page.

Row counts are instant (MyISAM stores them); the breakdowns scan the titles
table and take a second or two together, so results are cached until the next
import changes the data.
"""

import threading
from datetime import date
from typing import Any

from ..db import fetch_all, fetch_one
from ..text import unescape
from .common import TITLE_TYPES
from .status import get_status

TOP_LANGUAGES = 12
_lock = threading.Lock()
_cache: dict[str, Any] = {"key": None, "data": None}


def _compute() -> dict[str, Any]:
    totals = fetch_one(
        """
        SELECT (SELECT COUNT(*) FROM authors) AS authors,
               (SELECT COUNT(*) FROM titles) AS titles,
               (SELECT COUNT(*) FROM titles WHERE title_parent <> 0) AS variants,
               (SELECT COUNT(*) FROM series) AS series,
               (SELECT COUNT(*) FROM pubs) AS publications,
               (SELECT COUNT(*) FROM publishers) AS publishers,
               (SELECT COUNT(*) FROM pub_series) AS pub_series,
               (SELECT COUNT(*) FROM awards) AS awards,
               (SELECT COUNT(*) FROM award_types) AS award_types,
               (SELECT COUNT(*) FROM pseudonyms) AS pseudonyms,
               (SELECT COUNT(*) FROM tags) AS tags,
               (SELECT COUNT(DISTINCT title_language) FROM titles) AS languages
        """
    )

    by_type_rows = {r["title_ttype"]: r["n"] for r in fetch_all(
        "SELECT title_ttype, COUNT(*) AS n FROM titles GROUP BY title_ttype"
    )}
    by_type = sorted(
        ({"label": plural, "count": by_type_rows[t]} for t, (_, plural) in TITLE_TYPES.items() if by_type_rows.get(t)),
        key=lambda r: -r["count"],
    )

    lang_rows = fetch_all(
        """
        SELECT l.lang_name, COUNT(*) AS n
        FROM titles t JOIN languages l ON l.lang_id = t.title_language
        GROUP BY l.lang_name ORDER BY n DESC
        """
    )
    by_language = [{"label": unescape(r["lang_name"]), "count": r["n"]} for r in lang_rows[:TOP_LANGUAGES]]
    rest = lang_rows[TOP_LANGUAGES:]
    if rest:
        by_language.append({
            "label": f"{len(rest)} other languages",
            "count": sum(r["n"] for r in rest),
            "other": True,
        })

    # Original (parent) titles by decade of first publication.
    decade_rows = fetch_all(
        """
        SELECT FLOOR(YEAR(title_copyright) / 10) * 10 AS decade, COUNT(*) AS n
        FROM titles
        WHERE title_parent = 0 AND YEAR(title_copyright) BETWEEN 1 AND 2999
        GROUP BY decade ORDER BY decade
        """
    )
    before_1900 = sum(r["n"] for r in decade_rows if r["decade"] < 1900)
    this_decade = date.today().year // 10 * 10
    by_decade = ([{"label": "Before 1900", "count": before_1900}] if before_1900 else []) + [
        {"label": f"{int(r['decade'])}s", "count": r["n"], "partial": int(r["decade"]) == this_decade}
        for r in decade_rows if 1900 <= r["decade"] <= this_decade
    ]

    return {
        "totals": totals,
        "by_type": by_type,
        "by_language": by_language,
        "by_decade": by_decade,
    }


def get_stats() -> dict[str, Any]:
    """Statistics, recomputed only when the import time changes."""
    key = get_status().get("imported_at")
    with _lock:
        if _cache["data"] is None or _cache["key"] != key:
            _cache["data"] = _compute()
            _cache["key"] = key
        return _cache["data"]


def warm_cache() -> None:
    """Compute the cached counts in the background, in parallel, so the first visitor doesn't wait."""
    from . import browse, chrono

    def run(fn):
        try:
            fn()
        except Exception:
            pass

    for fn in (get_stats, browse.letter_counts, chrono.year_counts):
        threading.Thread(target=run, args=(fn,), name=f"warm-{fn.__module__}", daemon=True).start()
