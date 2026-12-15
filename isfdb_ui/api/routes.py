"""Read-only JSON API under /api/v1. Shares the query layer with the HTML pages."""

import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from ..queries import authors, search, series, status, titles
from ..text import partial_date
from . import models as m

router = APIRouter(prefix="/api/v1", responses={404: {"model": m.Error, "description": "Not found"}})

MAX_LIMIT = 100
_HREF_RE = re.compile(r'href="/(?!/)')


# --- Converters from query-layer dicts --------------------------------------

def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _html(value: str | None, request: Request) -> str | None:
    """Make the site-relative links in sanitized note HTML absolute."""
    return _HREF_RE.sub(f'href="{_base(request)}/', value) if value else value


def _title_ref(d: dict[str, Any]) -> dict[str, Any]:
    date, year, date_status = partial_date(d.get("date_raw"))
    return {
        "id": d["id"],
        "title": d["title"],
        "type": d["type"] or "",
        "type_label": d["type_label"],
        "date": date,
        "year": year,
        "date_status": date_status,
        "language": d.get("language"),
        "authors": d.get("authors", []),
    }


def _date_only(raw: str | None) -> str | None:
    return partial_date(raw)[0]


def _author_series(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": n["id"],
            "name": n["name"],
            "title_count": n["count"],
            "total_titles": n["total"],
            "first_year": int(n["first_year"]) if n["first_year"] else None,
            "children": _author_series(n["children"]),
        }
        for n in nodes
    ]


def _limit() -> Any:
    return Query(50, ge=1, le=MAX_LIMIT, description=f"Items per page (at most {MAX_LIMIT}).")


# --- Endpoints ----------------------------------------------------------------

@router.get("/authors/{author_id}", response_model=m.Author, tags=["authors"], summary="Get an author")
def get_author(request: Request, author_id: int):
    """An author with their alternate names, links, title counts per type and series.

    The titles themselves come from `/authors/{author_id}/titles`."""
    a = authors.get_author(author_id)
    if a is None:
        raise HTTPException(404, "No author with that id")
    return {
        "id": a["id"],
        "name": a["name"],
        "legal_name": a["legal_name"] or None,
        "birthplace": a["birthplace"] or None,
        "birth_date": _date_only(a["birthdate_raw"]),
        "death_date": _date_only(a["deathdate_raw"]),
        "language": a["language"],
        "image": a["image"],
        "note": _html(a["note"], request),
        "alternate_names": a["alternate_names"],
        "real_names": a["real_names"],
        "other_spellings": a["other_spellings"],
        "links": a["links"],
        "title_counts": authors.type_counts(author_id),
        "series": _author_series(authors.author_series(author_id)),
        "page_url": f"{_base(request)}/author/{author_id}",
    }


@router.get(
    "/authors/{author_id}/titles", response_model=m.Page[m.AuthorTitle], tags=["authors"],
    summary="List an author's titles",
)
def get_author_titles(
    author_id: int,
    type: m.TitleType | None = Query(None, description="Only titles of this type."),
    limit: int = _limit(),
    offset: int = Query(0, ge=0),
):
    """The author's bibliography, oldest first, the same entries as on the author page.

    Titles published under one of the author's pseudonyms are included, with
    `variant_of` pointing to the main title."""
    if authors.get_author(author_id) is None:
        raise HTTPException(404, "No author with that id")
    counts = authors.type_counts(author_id)
    ttype = type.value if type else None
    total = sum(c["count"] for c in counts if ttype is None or c["type"] == ttype)
    entries = authors.bibliography(author_id, ttype, limit, offset, exclude_author=False) if total else []
    items = []
    for e in entries:
        item = _title_ref(e)
        item.update(
            parent_id=e["parent_id"],
            length=e["storylen"] or None,
            series=e["series"],
            variant_of=_title_ref(e["variant_of"]) if e["variant_of"] else None,
            variants=[_title_ref(v) for v in e["variants"]],
        )
        items.append(item)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/series/{series_id}", response_model=m.Series, tags=["series"], summary="Get a series")
def get_series(request: Request, series_id: int):
    s = series.get_series(series_id)
    if s is None:
        raise HTTPException(404, "No series with that id")
    return {
        "id": s["id"],
        "name": s["name"],
        "note": _html(s["note"], request),
        "parents": s["breadcrumb"],
        "children": s["children"],
        "other_names": s["other_names"],
        "title_count": s["title_count"],
        "links": s["links"],
        "page_url": f"{_base(request)}/series/{series_id}",
    }


@router.get(
    "/series/{series_id}/titles", response_model=m.Page[m.SeriesTitle], tags=["series"],
    summary="List the titles in a series",
)
def get_series_titles(series_id: int, limit: int = _limit(), offset: int = Query(0, ge=0)):
    """Titles in series order. Sub-series are not included; see `children` on the series."""
    s = series.get_series(series_id)
    if s is None:
        raise HTTPException(404, "No series with that id")
    entries = series.series_titles(series_id, limit, offset) if s["title_count"] else []
    items = []
    for e in entries:
        item = _title_ref(e)
        item.update(parent_id=e["parent_id"], length=e["storylen"] or None, position=e["position"])
        items.append(item)
    return {"total": s["title_count"], "limit": limit, "offset": offset, "items": items}


@router.get("/titles/{title_id}", response_model=m.Title, tags=["titles"], summary="Get a title")
def get_title(request: Request, title_id: int):
    t = titles.get_title(title_id)
    if t is None:
        raise HTTPException(404, "No title with that id")
    out = _title_ref(t)
    out.update(
        parent_id=t["parent_id"],
        length=t["storylen"] or None,
        translator=t["translator"],
        synopsis=_html(t["synopsis"], request),
        note=_html(t["note"], request),
        flags=t["flags"],
        series=t["series"],
        variant_of=_title_ref(t["variant_of"]) if t["variant_of"] else None,
        variants=[_title_ref(v) for v in t["variants"]],
        subjects=t["subjects"],
        interviewees=t["interviewees"],
        reviewed_titles=[_title_ref(r) for r in t["reviewed_titles"]],
        links=t["links"],
        page_url=f"{_base(request)}/title/{title_id}",
    )
    return out


def _same(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


@router.get("/search", response_model=m.SearchResults, response_model_exclude_unset=True, tags=["search"],
            summary="Search by name or title")
def search_all(
    q: str = Query(..., min_length=1, description="Name or title to look for."),
    type: Literal["author", "series", "title"] | None = Query(None, description="Search only this kind (default: all)."),
    exact: bool = Query(False, description="Only exact matches (case-insensitive)."),
    limit: int = Query(20, ge=1, le=MAX_LIMIT, description=f"Matches per kind (at most {MAX_LIMIT})."),
):
    """Matches ranked like the search page: exact first, then prefix, then other matches."""
    result: dict[str, Any] = {"query": q}
    if type in (None, "author"):
        found = search.search_authors(q, limit)
        result["authors"] = [
            {"id": a["id"], "name": a["name"], "born": int(a["born"]) if a["born"] else None,
             "died": int(a["died"]) if a["died"] else None}
            for a in found if not exact or _same(a["name"], q)
        ]
    if type in (None, "series"):
        result["series"] = [s for s in search.search_series(q, limit) if not exact or _same(s["name"], q)]
    if type in (None, "title"):
        result["titles"] = [
            _title_ref(t) for t in search.search_titles(q, limit) if not exact or _same(t["title"], q)
        ]
    return result


@router.get("/status", response_model=m.Status, tags=["status"], summary="Data freshness")
def get_status():
    """When the database was last imported, and whether that is overdue."""
    s = status.get_status()
    return {k: s[k] for k in ("stale", "imported_at", "data_as_of", "import_age_days", "max_age_days")}
