"""Series lookups."""

from typing import Any

from ..db import fetch_all, fetch_one, fetch_value
from ..text import to_db_text, unescape
from .common import TITLE_COLUMNS, authors_for_titles, get_note, series_position, title_summary, web_links

# Titles that belong in a series listing: parent titles, plus variants whose
# parent is not itself in the same series.
_SERIES_WHERE = """
    t.series_id = :id
    AND (t.title_parent = 0 OR NOT EXISTS (
        SELECT 1 FROM titles p WHERE p.title_id = t.title_parent AND p.series_id = :id))
"""


def get_series(series_id: int) -> dict[str, Any] | None:
    row = fetch_one(
        """
        SELECT series_id, series_title, series_parent, series_note_id
        FROM series WHERE series_id = :id
        """,
        id=series_id,
    )
    if row is None:
        return None

    # Walk up the parent chain (guarding against cycles).
    breadcrumb = []
    parent_id, seen = row["series_parent"], {series_id}
    while parent_id and parent_id not in seen and len(breadcrumb) < 20:
        seen.add(parent_id)
        parent = fetch_one(
            "SELECT series_id, series_title, series_parent FROM series WHERE series_id = :id", id=parent_id
        )
        if not parent:
            break
        breadcrumb.insert(0, {"id": parent["series_id"], "name": unescape(parent["series_title"])})
        parent_id = parent["series_parent"]

    children = fetch_all(
        """
        SELECT series_id, series_title, series_parent_position FROM series
        WHERE series_parent = :id
        ORDER BY series_parent_position IS NULL, series_parent_position, series_title
        """,
        id=series_id,
    )
    other_names = fetch_all(
        "SELECT trans_series_name FROM trans_series WHERE series_id = :id ORDER BY trans_series_name",
        id=series_id,
    )
    title_count = fetch_value(
        f"SELECT COUNT(*) FROM titles t WHERE {_SERIES_WHERE}", id=series_id
    )

    return {
        "id": row["series_id"],
        "name": unescape(row["series_title"]),
        "note": get_note(row["series_note_id"]),
        "breadcrumb": breadcrumb,
        "children": [
            {"id": c["series_id"], "name": unescape(c["series_title"]), "position": c["series_parent_position"]}
            for c in children
        ],
        "other_names": [unescape(n["trans_series_name"]) for n in other_names],
        "title_count": title_count,
        "links": web_links("series", series_id),
    }


def series_titles(series_id: int, limit: int, offset: int = 0) -> list[dict[str, Any]]:
    rows = fetch_all(
        f"""
        SELECT {TITLE_COLUMNS}
        FROM titles t
        WHERE {_SERIES_WHERE}
        ORDER BY t.title_seriesnum IS NULL, t.title_seriesnum, t.title_seriesnum_2,
                 t.title_copyright IN ('0000-00-00', '8888-00-00'), t.title_copyright, t.title_title
        LIMIT :limit OFFSET :offset
        """,
        id=series_id,
        limit=limit,
        offset=offset,
    )
    authors = authors_for_titles(r["title_id"] for r in rows)
    entries = []
    for r in rows:
        e = title_summary(r)
        e["position"] = series_position(r["title_seriesnum"], r["title_seriesnum_2"])
        e["authors"] = authors.get(r["title_id"], [])
        entries.append(e)
    return entries


def find_series_ids_by_name(name: str) -> list[int]:
    rows = fetch_all(
        "SELECT series_id FROM series WHERE series_title = :name ORDER BY series_id LIMIT 2",
        name=to_db_text(name),
    )
    return [r["series_id"] for r in rows]
