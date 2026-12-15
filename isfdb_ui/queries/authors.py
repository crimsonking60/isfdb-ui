"""Author lookups."""

from typing import Any

from ..db import fetch_all, fetch_one
from ..text import format_date, render_note, to_db_text, unescape
from .common import (
    TITLE_COLUMNS,
    TITLE_TYPES,
    authors_for_titles,
    get_note,
    ids_sql,
    languages_by_id,
    series_position,
    title_summary,
    variants_for,
    web_links,
)

# Titles credited to the author (status 1) that belong in their bibliography:
# parent titles, plus variants whose parent is credited to someone else
# (e.g. a pseudonym's page lists the books published under that name).
_BIBLIOGRAPHY_WHERE = """
    ca.author_id = :id AND ca.ca_status = 1
    AND (t.title_parent = 0 OR NOT EXISTS (
        SELECT 1 FROM canonical_author p
        WHERE p.title_id = t.title_parent AND p.author_id = :id AND p.ca_status = 1))
"""


def get_author(author_id: int) -> dict[str, Any] | None:
    row = fetch_one(
        """
        SELECT author_id, author_canonical, author_legalname, author_birthplace,
               CAST(author_birthdate AS CHAR) AS birthdate, CAST(author_deathdate AS CHAR) AS deathdate,
               author_wikipedia, author_imdb, author_image, author_language, author_note, note_id
        FROM authors WHERE author_id = :id
        """,
        id=author_id,
    )
    if row is None:
        return None

    alternate_names = fetch_all(
        """
        SELECT a.author_id, a.author_canonical FROM pseudonyms p
        JOIN authors a ON a.author_id = p.pseudonym
        WHERE p.author_id = :id ORDER BY a.author_canonical
        """,
        id=author_id,
    )
    real_names = fetch_all(
        """
        SELECT a.author_id, a.author_canonical FROM pseudonyms p
        JOIN authors a ON a.author_id = p.author_id
        WHERE p.pseudonym = :id ORDER BY a.author_canonical
        """,
        id=author_id,
    )
    other_spellings = fetch_all(
        "SELECT trans_author_name FROM trans_authors WHERE author_id = :id ORDER BY trans_author_name",
        id=author_id,
    )
    return {
        "id": row["author_id"],
        "name": unescape(row["author_canonical"]),
        "legal_name": unescape(row["author_legalname"]),
        "birthplace": unescape(row["author_birthplace"]),
        "birthdate": format_date(row["birthdate"]) if row["birthdate"] else None,
        "deathdate": format_date(row["deathdate"]) if row["deathdate"] else None,
        "birthdate_raw": row["birthdate"],
        "deathdate_raw": row["deathdate"],
        "language": languages_by_id().get(row["author_language"] or 0),
        "image": row["author_image"] or None,
        "note": render_note(row["author_note"]) or get_note(row["note_id"]),
        "alternate_names": [
            {"id": a["author_id"], "name": unescape(a["author_canonical"])} for a in alternate_names
        ],
        "real_names": [{"id": a["author_id"], "name": unescape(a["author_canonical"])} for a in real_names],
        "other_spellings": [unescape(s["trans_author_name"]) for s in other_spellings],
        "links": web_links("author", author_id, [row["author_wikipedia"], row["author_imdb"]]),
    }


def find_author_ids_by_name(name: str) -> list[int]:
    rows = fetch_all(
        "SELECT author_id FROM authors WHERE author_canonical = :name ORDER BY author_id LIMIT 2",
        name=to_db_text(name),
    )
    return [r["author_id"] for r in rows]


def type_counts(author_id: int) -> list[dict[str, Any]]:
    """Number of bibliography entries per title type, in display order."""
    rows = fetch_all(
        f"""
        SELECT t.title_ttype, COUNT(*) AS n
        FROM canonical_author ca JOIN titles t ON t.title_id = ca.title_id
        WHERE {_BIBLIOGRAPHY_WHERE}
        GROUP BY t.title_ttype
        """,
        id=author_id,
    )
    counts = {r["title_ttype"]: r["n"] for r in rows}
    return [
        {"type": t, "label": plural, "count": counts[t]}
        for t, (_, plural) in TITLE_TYPES.items()
        if counts.get(t)
    ]


def bibliography(
    author_id: int, ttype: str | None, limit: int, offset: int = 0, exclude_author: bool = True
) -> list[dict[str, Any]]:
    """One page of an author's titles, oldest first, with variants attached.

    `ttype` limits it to one title type (None: all types). With `exclude_author`,
    each entry's `authors` lists only the co-authors.
    """
    type_filter = "AND t.title_ttype = :ttype" if ttype else ""
    rows = fetch_all(
        f"""
        SELECT {TITLE_COLUMNS}, s.series_title
        FROM canonical_author ca
        JOIN titles t ON t.title_id = ca.title_id
        LEFT JOIN series s ON s.series_id = t.series_id
        WHERE {_BIBLIOGRAPHY_WHERE} {type_filter}
        ORDER BY t.title_copyright IN ('0000-00-00', '8888-00-00'), t.title_copyright, t.title_title
        LIMIT :limit OFFSET :offset
        """,
        id=author_id,
        ttype=ttype,
        limit=limit,
        offset=offset,
    )
    title_ids = [r["title_id"] for r in rows]
    parent_ids = [r["title_parent"] for r in rows if r["title_parent"]]
    co_authors = authors_for_titles(title_ids + parent_ids)
    variants = variants_for(r["title_id"] for r in rows if not r["title_parent"])
    parents = {}
    if parent_ids:
        parents = {
            p["title_id"]: p
            for p in fetch_all(
                f"SELECT {TITLE_COLUMNS} FROM titles t WHERE t.title_id IN ({','.join(str(int(i)) for i in parent_ids)})"
            )
        }

    entries = []
    for r in rows:
        e = title_summary(r)
        e["authors"] = [
            a for a in co_authors.get(r["title_id"], []) if not (exclude_author and a["id"] == author_id)
        ]
        e["series"] = (
            {"id": r["series_id"], "name": unescape(r["series_title"]),
             "position": series_position(r["title_seriesnum"], r["title_seriesnum_2"])}
            if r["series_id"] and r["series_title"] is not None else None
        )
        e["variants"] = variants.get(r["title_id"], [])
        parent = parents.get(r["title_parent"]) if r["title_parent"] else None
        if parent:
            e["variant_of"] = title_summary(parent)
            e["variant_of"]["authors"] = co_authors.get(parent["title_id"], [])
        else:
            e["variant_of"] = None
        entries.append(e)
    return entries


def most_viewed(limit: int = 40) -> list[dict[str, Any]]:
    rows = fetch_all(
        """
        SELECT author_id, author_canonical FROM authors
        ORDER BY author_annualviews DESC LIMIT :limit
        """,
        limit=limit,
    )
    return [{"id": r["author_id"], "name": unescape(r["author_canonical"])} for r in rows]


def author_series(author_id: int) -> list[dict[str, Any]]:
    """Series the author has titles in, as a tree: parent series hold their sub-series.

    Each node has the author's title count, the series' total title count and the
    first year the author appears in it. Parent series the author has no titles in
    are included so sub-series sit in context (their own count is 0).
    """
    rows = fetch_all(
        f"""
        SELECT t.series_id, COUNT(*) AS n,
               MIN(NULLIF(LEFT(CAST(t.title_copyright AS CHAR), 4), '0000')) AS first_year
        FROM canonical_author ca JOIN titles t ON t.title_id = ca.title_id
        WHERE {_BIBLIOGRAPHY_WHERE} AND t.series_id IS NOT NULL AND t.series_id <> 0
        GROUP BY t.series_id
        """,
        id=author_id,
    )
    if not rows:
        return []
    own = {r["series_id"]: r for r in rows}

    # Load the series and walk up to their ancestors.
    nodes: dict[int, dict[str, Any]] = {}
    pending = set(own)
    for _ in range(20):  # depth guard against cycles
        pending -= nodes.keys()
        if not pending:
            break
        for s in fetch_all(
            f"""
            SELECT series_id, series_title, series_parent, series_parent_position
            FROM series WHERE series_id IN ({ids_sql(pending)})
            """
        ):
            r = own.get(s["series_id"])
            first = r["first_year"] if r else None
            nodes[s["series_id"]] = {
                "id": s["series_id"],
                "name": unescape(s["series_title"]),
                "parent": s["series_parent"] or None,
                "position": s["series_parent_position"],
                "count": r["n"] if r else 0,
                "first_year": first if first and first not in ("8888", "9999") else None,
                "children": [],
            }
        pending = {n["parent"] for n in nodes.values() if n["parent"]}

    totals = {
        r["series_id"]: r["n"]
        for r in fetch_all(
            f"""
            SELECT series_id, COUNT(*) AS n FROM titles
            WHERE series_id IN ({ids_sql(nodes)}) AND title_parent = 0
            GROUP BY series_id
            """
        )
    }
    roots = []
    for node in nodes.values():
        node["total"] = totals.get(node["id"], 0)
        parent = nodes.get(node["parent"]) if node["parent"] else None
        if parent and parent is not node:
            parent["children"].append(node)
        else:
            roots.append(node)

    def sort_tree(items: list[dict[str, Any]], by_position: bool) -> int | None:
        for item in items:
            child_first = sort_tree(item["children"], True)
            years = [y for y in (item["first_year"], child_first) if y]
            item["sort_year"] = min(years) if years else None
        items.sort(key=lambda n: (
            by_position and n["position"] is None, n["position"] if by_position and n["position"] is not None else 0,
            n["sort_year"] is None, n["sort_year"] or "", n["name"].lower(),
        ))
        years = [i["sort_year"] for i in items if i["sort_year"]]
        return min(years) if years else None

    sort_tree(roots, False)
    return roots
