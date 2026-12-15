"""Alphabetical author browsing.

Authors are filed by last name (`author_lastname`, which ISFDB keeps in Latin
letters even for names written in other scripts), falling back to the canonical
name when it is empty. Letters A-Z are case-insensitive; everything else
(digits, punctuation, accented letters) is filed under "other".
"""

import string
import threading
from typing import Any

from ..db import fetch_all, fetch_value
from ..text import unescape, year_of
from .status import get_status

LETTERS = list(string.ascii_uppercase)
OTHER = "other"

_SORT_KEY = "COALESCE(NULLIF(TRIM(author_lastname), ''), author_canonical)"
_INITIAL = f"UPPER(LEFT({_SORT_KEY}, 1)) COLLATE latin1_bin"

_lock = threading.Lock()
_cache: dict[str, Any] = {"key": None, "data": None}


def _letter_where(letter: str) -> tuple[str, dict[str, Any]]:
    if letter == OTHER:
        return f"NOT ({_INITIAL} BETWEEN 'A' AND 'Z')", {}
    return f"{_INITIAL} = :letter", {"letter": letter}


def letter_counts() -> list[dict[str, Any]]:
    """[{letter, count}] for A-Z and "other", cached until the next import."""
    key = get_status().get("imported_at")
    with _lock:
        if _cache["data"] is None or _cache["key"] != key:
            rows = fetch_all(f"SELECT {_INITIAL} AS initial, COUNT(*) AS n FROM authors GROUP BY initial")
            counts = {letter: 0 for letter in LETTERS}
            other = 0
            for r in rows:
                initial = r["initial"] or ""
                if initial in counts:
                    counts[initial] += r["n"]
                else:
                    other += r["n"]
            data = [{"letter": letter, "count": counts[letter]} for letter in LETTERS]
            data.append({"letter": OTHER, "count": other})
            _cache.update(key=key, data=data)
        return _cache["data"]


def normalize_letter(value: str) -> str | None:
    value = value.strip()
    if value.lower() == OTHER:
        return OTHER
    if len(value) == 1 and value.upper() in LETTERS:
        return value.upper()
    return None


def count_authors(letter: str) -> int:
    where, params = _letter_where(letter)
    return fetch_value(f"SELECT COUNT(*) FROM authors WHERE {where}", **params) or 0


def authors_by_letter(letter: str, limit: int, offset: int) -> list[dict[str, Any]]:
    where, params = _letter_where(letter)
    rows = fetch_all(
        f"""
        SELECT author_id, author_canonical, {_SORT_KEY} AS sort_name,
               CAST(author_birthdate AS CHAR) AS birthdate, CAST(author_deathdate AS CHAR) AS deathdate
        FROM authors
        WHERE {where}
        ORDER BY sort_name, author_canonical, author_id
        LIMIT :limit OFFSET :offset
        """,
        limit=limit,
        offset=offset,
        **params,
    )
    return [
        {
            "id": r["author_id"],
            "name": unescape(r["author_canonical"]),
            "sort_name": unescape(r["sort_name"]),
            "born": year_of(r["birthdate"]),
            "died": year_of(r["deathdate"]),
        }
        for r in rows
    ]
