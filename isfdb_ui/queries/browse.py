"""Alphabetical author browsing.

Authors are filed by last name (`author_lastname`, which ISFDB keeps in Latin
letters even for names written in other scripts), falling back to the canonical
name when it is empty. Letters A-Z are case-insensitive.

The few names that don't start with a plain letter in the database (e.g.
"'Saki'", "'Abdallah", "@Mike") are filed in Python: leading punctuation is
skipped and accents are folded, so they land under S, A, M, ... in the right
place. Only names that then start with a digit or a non-Latin character stay
under "other" (shown as #).
"""

import string
import threading
import unicodedata
from typing import Any

from ..db import fetch_all, fetch_one
from ..text import to_db_text, unescape, year_of
from .status import get_status

LETTERS = list(string.ascii_uppercase)
OTHER = "other"

_SORT_KEY = "COALESCE(NULLIF(TRIM(author_lastname), ''), author_canonical)"
_INITIAL = f"UPPER(LEFT({_SORT_KEY}, 1)) COLLATE latin1_bin"
_AUTHOR_COLUMNS = f"""
    author_id, author_canonical, {_SORT_KEY} AS sort_name,
    CAST(author_birthdate AS CHAR) AS birthdate, CAST(author_deathdate AS CHAR) AS deathdate
"""

_lock = threading.Lock()
_cache: dict[str, Any] = {"key": None, "data": None}


def filing_key(sort_name: str) -> tuple[str, str]:
    """(letter or OTHER, name as filed) for a raw sort name from the database."""
    name = unescape(sort_name or "")
    cleaned = name.lstrip("".join(ch for ch in set(name) if not ch.isalnum()))
    cleaned = cleaned.rstrip("'\"]»›)")  # closing quote of e.g. 'Saki'

    folded = "".join(c for c in unicodedata.normalize("NFKD", cleaned) if not unicodedata.combining(c))
    initial = folded[:1].upper()
    return (initial if initial in LETTERS else OTHER), cleaned or name


def _author(row: dict[str, Any], sort_name: str | None = None) -> dict[str, Any]:
    return {
        "id": row["author_id"],
        "name": unescape(row["author_canonical"]),
        "sort_name": sort_name if sort_name is not None else unescape(row["sort_name"]),
        "born": year_of(row["birthdate"]),
        "died": year_of(row["deathdate"]),
    }


def _compute() -> dict[str, Any]:
    rows = fetch_all(f"SELECT {_INITIAL} AS initial, COUNT(*) AS n FROM authors GROUP BY initial")
    sql_counts = {letter: 0 for letter in LETTERS}
    for r in rows:
        if (r["initial"] or "") in sql_counts:
            sql_counts[r["initial"]] += r["n"]

    # Names the database files outside A-Z: refile them here.
    extras: dict[str, list[dict[str, Any]]] = {letter: [] for letter in LETTERS + [OTHER]}
    for r in fetch_all(f"SELECT {_AUTHOR_COLUMNS} FROM authors WHERE NOT ({_INITIAL} BETWEEN 'A' AND 'Z')"):
        letter, filed_as = filing_key(r["sort_name"])
        extras[letter].append({"author": _author(r, filed_as), "key": filed_as})

    # Where each refiled name falls among the database-sorted names of its letter:
    # count the names before it, all in a single scan of the table.
    refiled = [e for letter in LETTERS for e in extras[letter]]
    if refiled:
        params: dict[str, Any] = {}
        sums = []
        for i, e in enumerate(refiled):
            letter, _ = filing_key(e["key"])
            params[f"l{i}"], params[f"k{i}"] = letter, to_db_text(e["key"])
            sums.append(f"SUM({_INITIAL} = :l{i} AND {_SORT_KEY} < :k{i}) AS r{i}")
        ranks = fetch_one(f"SELECT {', '.join(sums)} FROM authors", **params)
        for i, e in enumerate(refiled):
            e["rank"] = int(ranks[f"r{i}"] or 0)
    for letter in LETTERS:
        extras[letter].sort(key=lambda e: (e["rank"], e["key"].casefold()))
    extras[OTHER].sort(key=lambda e: e["key"].casefold())

    counts = [{"letter": letter, "count": sql_counts[letter] + len(extras[letter])} for letter in LETTERS]
    counts.append({"letter": OTHER, "count": len(extras[OTHER])})
    return {"counts": counts, "extras": extras}


def _data() -> dict[str, Any]:
    key = get_status().get("imported_at")
    with _lock:
        if _cache["data"] is None or _cache["key"] != key:
            _cache.update(key=key, data=_compute())
        return _cache["data"]


def letter_counts() -> list[dict[str, Any]]:
    """[{letter, count}] for A-Z and "other", cached until the next import."""
    return _data()["counts"]


def normalize_letter(value: str) -> str | None:
    value = value.strip()
    if value.lower() == OTHER:
        return OTHER
    if len(value) == 1 and value.upper() in LETTERS:
        return value.upper()
    return None


def count_authors(letter: str) -> int:
    return next(c["count"] for c in letter_counts() if c["letter"] == letter)


def authors_by_letter(letter: str, limit: int, offset: int) -> list[dict[str, Any]]:
    """One page of authors filed under `letter`, in filing order."""
    extras = _data()["extras"][letter]
    if letter == OTHER:
        return [e["author"] for e in extras[offset:offset + limit]]

    # Merge the database-sorted names with the refiled ones: the i-th refiled
    # name sits at position rank + i in the combined list.
    positions = {e["rank"] + i: e for i, e in enumerate(extras)}
    in_page = {p: e for p, e in positions.items() if offset <= p < offset + limit}
    before = sum(1 for p in positions if p < offset)
    rows = fetch_all(
        f"""
        SELECT {_AUTHOR_COLUMNS}
        FROM authors
        WHERE {_INITIAL} = :letter
        ORDER BY sort_name, author_canonical, author_id
        LIMIT :limit OFFSET :offset
        """,
        letter=letter,
        limit=limit - len(in_page),
        offset=offset - before,
    )
    from_db = iter(rows)
    page = []
    for pos in range(offset, offset + limit):
        if pos in in_page:
            page.append(in_page[pos]["author"])
        else:
            row = next(from_db, None)
            if row is None:
                break
            page.append(_author(row))
    # Refiled names past the last database row (e.g. after the final "Z...").
    page += [e["author"] for p, e in sorted(in_page.items()) if p >= offset + len(page)][: limit - len(page)]
    return page
