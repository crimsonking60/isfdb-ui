"""Search across authors, series and titles."""

import re
from typing import Any

from ..db import fetch_all
from ..text import like_escape, to_db_text, unescape, year_of
from .common import TITLE_COLUMNS, authors_for_titles, title_summary

# MyISAM full-text index ignores words shorter than ft_min_word_len (4).
_FT_MIN_WORD = 4
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _prepare(query: str) -> str:
    return to_db_text(" ".join(query.split()))


def search_authors(query: str, limit: int = 50) -> list[dict[str, Any]]:
    q = _prepare(query)
    if not q:
        return []
    esc = like_escape(q)
    rows = fetch_all(
        """
        SELECT author_id, author_canonical, CAST(author_birthdate AS CHAR) AS birthdate,
               CAST(author_deathdate AS CHAR) AS deathdate,
               CASE WHEN author_canonical = :q THEN 0
                    WHEN author_canonical LIKE :prefix THEN 1
                    WHEN author_lastname LIKE :prefix THEN 2
                    ELSE 3 END AS rnk
        FROM authors
        WHERE author_canonical LIKE :contains OR author_lastname LIKE :prefix
        ORDER BY rnk, author_annualviews DESC, author_canonical
        LIMIT :limit
        """,
        q=q,
        prefix=esc + "%",
        contains="%" + esc + "%",
        limit=limit,
    )
    return [
        {
            "id": r["author_id"],
            "name": unescape(r["author_canonical"]),
            "born": year_of(r["birthdate"]),
            "died": year_of(r["deathdate"]),
        }
        for r in rows
    ]


def search_series(query: str, limit: int = 50) -> list[dict[str, Any]]:
    q = _prepare(query)
    if not q:
        return []
    esc = like_escape(q)
    rows = fetch_all(
        """
        SELECT series_id, series_title,
               CASE WHEN series_title = :q THEN 0
                    WHEN series_title LIKE :prefix THEN 1
                    ELSE 2 END AS rnk
        FROM series
        WHERE series_title LIKE :contains
        ORDER BY rnk, CHAR_LENGTH(series_title), series_title
        LIMIT :limit
        """,
        q=q,
        prefix=esc + "%",
        contains="%" + esc + "%",
        limit=limit,
    )
    return [{"id": r["series_id"], "name": unescape(r["series_title"])} for r in rows]


def search_titles(query: str, limit: int = 50) -> list[dict[str, Any]]:
    q = _prepare(query)
    if not q:
        return []
    esc = like_escape(q)
    words = _WORD_RE.findall(q)
    long_words = [w for w in words if len(w) >= _FT_MIN_WORD and w.isascii()]

    rank = """
        CASE WHEN t.title_title = :q THEN 0 WHEN t.title_title LIKE :prefix THEN 1 ELSE 2 END
        + (t.title_parent <> 0) * 3
        + (t.title_ttype IN ('COVERART', 'INTERIORART', 'BACKCOVERART', 'REVIEW')) * 6
    """
    params: dict[str, Any] = {"q": q, "prefix": esc + "%", "limit": limit}
    rows: list[dict[str, Any]] = []

    if long_words:
        # Candidates from the full-text index (any word), then require every word.
        # No '+' operators: MyISAM drops stopwords, and a required stopword matches nothing.
        params["ft"] = " ".join(w + "*" for w in long_words)
        word_filters = []
        for i, w in enumerate(words):
            params[f"w{i}"] = "%" + like_escape(w) + "%"
            word_filters.append(f"t.title_title LIKE :w{i}")
        rows = fetch_all(
            f"""
            SELECT {TITLE_COLUMNS}, {rank} AS rnk
            FROM titles t
            WHERE MATCH(t.title_title) AGAINST(:ft IN BOOLEAN MODE) AND {' AND '.join(word_filters)}
            ORDER BY rnk, t.title_annualviews DESC, t.title_title
            LIMIT :limit
            """,
            **params,
        )

    if not rows:
        # Short words, stopwords only, or non-Latin text: prefix match on the indexed column.
        rows = fetch_all(
            f"""
            SELECT {TITLE_COLUMNS}, {rank} AS rnk
            FROM titles t
            WHERE t.title_title LIKE :prefix
            ORDER BY rnk, t.title_annualviews DESC, t.title_title
            LIMIT :limit
            """,
            **params,
        )

    authors = authors_for_titles(r["title_id"] for r in rows)
    results = []
    for r in rows:
        s = title_summary(r)
        s["authors"] = authors.get(r["title_id"], [])
        results.append(s)
    return results

