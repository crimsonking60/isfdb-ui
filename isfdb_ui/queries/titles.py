"""Title lookups."""

from typing import Any

from ..db import fetch_all, fetch_one
from ..text import unescape
from .common import (
    TITLE_COLUMNS,
    authors_for_titles,
    get_note,
    series_position,
    title_summary,
    variants_for,
    web_links,
)


def get_title(title_id: int) -> dict[str, Any] | None:
    row = fetch_one(
        f"""
        SELECT {TITLE_COLUMNS}, t.title_translator, t.title_synopsis, t.note_id, t.title_wikipedia,
               t.title_non_genre, t.title_graphic, t.title_nvz, t.title_jvn, s.series_title
        FROM titles t LEFT JOIN series s ON s.series_id = t.series_id
        WHERE t.title_id = :id
        """,
        id=title_id,
    )
    if row is None:
        return None

    title = title_summary(row)
    title["authors"] = authors_for_titles([title_id], status=1).get(title_id, [])
    title["subjects"] = authors_for_titles([title_id], status=2).get(title_id, [])  # reviewed authors
    title["interviewees"] = authors_for_titles([title_id], status=3).get(title_id, [])
    title["translator"] = unescape(row["title_translator"]) or None
    title["synopsis"] = get_note(row["title_synopsis"])
    title["note"] = get_note(row["note_id"])
    title["links"] = web_links("title", title_id, [row["title_wikipedia"]])
    title["flags"] = [
        label
        for col, label in (
            ("title_non_genre", "Non-genre"),
            ("title_graphic", "Graphic format"),
            ("title_nvz", "Novelization"),
            ("title_jvn", "Juvenile"),
        )
        if row[col] == "Yes"
    ]
    title["series"] = (
        {"id": row["series_id"], "name": unescape(row["series_title"]),
         "position": series_position(row["title_seriesnum"], row["title_seriesnum_2"])}
        if row["series_id"] and row["series_title"] is not None else None
    )

    title["variant_of"] = None
    if row["title_parent"]:
        parent = fetch_one(f"SELECT {TITLE_COLUMNS} FROM titles t WHERE t.title_id = :id", id=row["title_parent"])
        if parent:
            title["variant_of"] = title_summary(parent)
            title["variant_of"]["authors"] = authors_for_titles([parent["title_id"]]).get(parent["title_id"], [])

    title["variants"] = variants_for([title_id]).get(title_id, [])

    # For a review: the work being reviewed.
    title["reviewed_titles"] = []
    if row["title_ttype"] == "REVIEW":
        reviewed = fetch_all(
            f"""
            SELECT {TITLE_COLUMNS} FROM title_relationships tr
            JOIN titles t ON t.title_id = tr.title_id
            WHERE tr.review_id = :id
            """,
            id=title_id,
        )
        authors = authors_for_titles(r["title_id"] for r in reviewed)
        for r in reviewed:
            s = title_summary(r)
            s["authors"] = authors.get(r["title_id"], [])
            title["reviewed_titles"].append(s)

    return title
