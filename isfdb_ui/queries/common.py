"""Shared helpers for the query modules."""

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from ..db import fetch_all, fetch_one
from ..text import format_date, render_note, unescape, year_of

# Display order and labels for title types.
TITLE_TYPES: dict[str, tuple[str, str]] = {
    "NOVEL": ("Novel", "Novels"),
    "SHORTFICTION": ("Short fiction", "Short fiction"),
    "COLLECTION": ("Collection", "Collections"),
    "OMNIBUS": ("Omnibus", "Omnibuses"),
    "ANTHOLOGY": ("Anthology", "Anthologies"),
    "CHAPBOOK": ("Chapbook", "Chapbooks"),
    "SERIAL": ("Serial", "Serials"),
    "POEM": ("Poem", "Poems"),
    "NONFICTION": ("Nonfiction", "Nonfiction"),
    "ESSAY": ("Essay", "Essays"),
    "EDITOR": ("Editor", "Magazine editor"),
    "REVIEW": ("Review", "Reviews"),
    "INTERVIEW": ("Interview", "Interviews"),
    "COVERART": ("Cover art", "Cover art"),
    "INTERIORART": ("Interior art", "Interior art"),
    "BACKCOVERART": ("Back cover art", "Back cover art"),
}


def type_label(ttype: str | None) -> str:
    return TITLE_TYPES.get(ttype or "", (ttype or "", ""))[0]


def ids_sql(ids: Iterable[int]) -> str:
    """Render integer ids for an IN (...) list. Values are forced through int()."""
    unique = sorted({int(i) for i in ids})
    return ",".join(str(i) for i in unique) if unique else "NULL"


def get_note(note_id: int | None) -> str | None:
    if not note_id:
        return None
    row = fetch_one("SELECT note_note FROM notes WHERE note_id = :id", id=note_id)
    return render_note(row["note_note"]) if row else None


def authors_for_titles(title_ids: Iterable[int], status: int = 1) -> dict[int, list[dict[str, Any]]]:
    """Map title_id -> [{id, name}] for the given canonical_author status (1 = author)."""
    ids = ids_sql(title_ids)
    if ids == "NULL":
        return {}
    rows = fetch_all(
        f"""
        SELECT ca.title_id, a.author_id, a.author_canonical
        FROM canonical_author ca
        JOIN authors a ON a.author_id = ca.author_id
        WHERE ca.title_id IN ({ids}) AND ca.ca_status = :status
        ORDER BY ca.ca_id
        """,
        status=status,
    )
    result: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        result[r["title_id"]].append({"id": r["author_id"], "name": unescape(r["author_canonical"])})
    return result


def languages_by_id() -> dict[int, str]:
    global _LANGUAGES
    if _LANGUAGES is None:
        _LANGUAGES = {r["lang_id"]: r["lang_name"] for r in fetch_all("SELECT lang_id, lang_name FROM languages")}
    return _LANGUAGES


_LANGUAGES: dict[int, str] | None = None


def title_summary(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize a titles row (selected with date as CHAR) into a small dict."""
    return {
        "id": row["title_id"],
        "title": unescape(row["title_title"]),
        "type": row.get("title_ttype"),
        "type_label": type_label(row.get("title_ttype")),
        "date": format_date(row.get("title_copyright")),
        "date_raw": row.get("title_copyright"),
        "year": year_of(row.get("title_copyright")),
        "language": languages_by_id().get(row.get("title_language") or 0),
        "parent_id": row.get("title_parent") or None,
        "storylen": row.get("title_storylen"),
    }


TITLE_COLUMNS = """
    t.title_id, t.title_title, t.title_ttype, CAST(t.title_copyright AS CHAR) AS title_copyright,
    t.title_language, t.title_parent, t.title_storylen, t.series_id, t.title_seriesnum, t.title_seriesnum_2
"""


def series_position(num: int | None, num2: str | None) -> str | None:
    if num is None:
        return None
    return f"{num}.{num2}" if num2 else str(num)


def variants_for(parent_ids: Iterable[int]) -> dict[int, list[dict[str, Any]]]:
    """Map parent title id -> list of its variants (translations, retitlings, pseudonymous)."""
    ids = ids_sql(parent_ids)
    if ids == "NULL":
        return {}
    rows = fetch_all(
        f"""
        SELECT {TITLE_COLUMNS}
        FROM titles t
        WHERE t.title_parent IN ({ids})
        ORDER BY t.title_copyright, t.title_id
        """
    )
    authors = authors_for_titles(r["title_id"] for r in rows)
    result: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        v = title_summary(r)
        v["authors"] = authors.get(r["title_id"], [])
        result[r["title_parent"]].append(v)
    return result


_LINK_COLUMNS = {"author": "author_id", "title": "title_id", "series": "series_id"}


def link_label(url: str) -> str:
    """Short readable label for a web link: 'Wikipedia (en)', 'sf-encyclopedia.com', ..."""
    from urllib.parse import urlparse

    host = urlparse(url).hostname or url
    host = host.removeprefix("www.")
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2:] == ["wikipedia", "org"]:
        return f"Wikipedia ({parts[0]})"
    return host


def web_links(kind: str, record_id: int, extra: Iterable[str | None] = ()) -> list[dict[str, str]]:
    """Web links stored for an author, title or series (the `webpages` table), plus any extra URLs."""
    column = _LINK_COLUMNS[kind]
    urls = [u for u in extra if u]
    urls += [r["url"] for r in fetch_all(f"SELECT url FROM webpages WHERE {column} = :id ORDER BY url", id=record_id)]
    seen, links = set(), []
    for url in urls:
        url = url.strip()
        if url in seen or not url.startswith(("http://", "https://")):
            continue
        seen.add(url)
        links.append({"url": url, "label": link_label(url)})
    # Wikipedia first, then alphabetically by label.
    links.sort(key=lambda link: (not link["label"].startswith("Wikipedia"), link["label"]))
    return links
