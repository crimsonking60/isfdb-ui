"""HTML pages."""

import math
import time
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .queries import authors, search, series, titles
from .queries.common import TITLE_TYPES

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
router = APIRouter()

OVERVIEW_PER_TYPE = 25  # titles per type on the author overview
TYPE_PAGE_SIZE = 100  # titles per page when viewing one type
SERIES_PAGE_SIZE = 200
SEARCH_LIMIT = 50


def _pager(request: Request, page: int, total: int, size: int) -> dict:
    pages = max(1, math.ceil(total / size))

    def url(p: int) -> str:
        params = dict(request.query_params)
        params["page"] = str(p)
        return f"{request.url.path}?{urlencode(params)}"

    return {
        "page": page,
        "pages": pages,
        "total": total,
        "prev": url(page - 1) if page > 1 else None,
        "next": url(page + 1) if page < pages else None,
    }


_most_viewed_cache: tuple[float, list] = (0.0, [])


def _most_viewed() -> list:
    global _most_viewed_cache
    stamp, data = _most_viewed_cache
    if time.monotonic() - stamp > 3600 or not data:
        data = authors.most_viewed(40)
        _most_viewed_cache = (time.monotonic(), data)
    return data


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {"popular": _most_viewed()})


@router.get("/search", response_class=HTMLResponse)
def search_page(
    request: Request,
    q: str = Query("", max_length=200),
    kind: str = Query("all", pattern="^(all|author|series|title)$"),
):
    q = q.strip()
    results = {"author": [], "series": [], "title": []}
    if q:
        if kind in ("all", "author"):
            results["author"] = search.search_authors(q, SEARCH_LIMIT)
        if kind in ("all", "series"):
            results["series"] = search.search_series(q, SEARCH_LIMIT)
        if kind in ("all", "title"):
            results["title"] = search.search_titles(q, SEARCH_LIMIT)
    return templates.TemplateResponse(
        request, "search.html", {"q": q, "kind": kind, "results": results, "limit": SEARCH_LIMIT}
    )


@router.get("/author/name/{name:path}")
def author_by_name(name: str):
    ids = authors.find_author_ids_by_name(name)
    if len(ids) == 1:
        return RedirectResponse(f"/author/{ids[0]}", status_code=302)
    return RedirectResponse(f"/search?{urlencode({'q': name, 'kind': 'author'})}", status_code=302)


def _count_tree(nodes: list) -> int:
    """Series the author actually has titles in (parent-only nodes not counted)."""
    return sum((1 if n["count"] else 0) + _count_tree(n["children"]) for n in nodes)


@router.get("/author/{author_id}", response_class=HTMLResponse)
def author_page(request: Request, author_id: int, type: str | None = None, page: int = Query(1, ge=1)):
    author = authors.get_author(author_id)
    if author is None:
        raise HTTPException(404, "No author with that id")
    counts = authors.type_counts(author_id)

    author_series = []
    if type:
        if type not in TITLE_TYPES:
            raise HTTPException(404, "Unknown title type")
        total = next((c["count"] for c in counts if c["type"] == type), 0)
        pager = _pager(request, page, total, TYPE_PAGE_SIZE)
        sections = [{
            "type": type,
            "label": TITLE_TYPES[type][1],
            "count": total,
            "entries": authors.bibliography(author_id, type, TYPE_PAGE_SIZE, (page - 1) * TYPE_PAGE_SIZE),
        }]
    else:
        pager = None
        author_series = authors.author_series(author_id)
        sections = [
            {**c, "entries": authors.bibliography(author_id, c["type"], OVERVIEW_PER_TYPE)} for c in counts
        ]

    return templates.TemplateResponse(
        request,
        "author.html",
        {"author": author, "counts": counts, "sections": sections, "selected_type": type,
         "author_series": author_series, "series_count": _count_tree(author_series),
         "pager": pager, "overview_limit": OVERVIEW_PER_TYPE},
    )


@router.get("/series/name/{name:path}")
def series_by_name(name: str):
    ids = series.find_series_ids_by_name(name)
    if len(ids) == 1:
        return RedirectResponse(f"/series/{ids[0]}", status_code=302)
    return RedirectResponse(f"/search?{urlencode({'q': name, 'kind': 'series'})}", status_code=302)


@router.get("/series/{series_id}", response_class=HTMLResponse)
def series_page(request: Request, series_id: int, page: int = Query(1, ge=1)):
    s = series.get_series(series_id)
    if s is None:
        raise HTTPException(404, "No series with that id")
    pager = _pager(request, page, s["title_count"], SERIES_PAGE_SIZE)
    entries = series.series_titles(series_id, SERIES_PAGE_SIZE, (page - 1) * SERIES_PAGE_SIZE)
    return templates.TemplateResponse(
        request, "series.html", {"series": s, "entries": entries, "pager": pager}
    )


@router.get("/title/{title_id}", response_class=HTMLResponse)
def title_page(request: Request, title_id: int):
    t = titles.get_title(title_id)
    if t is None:
        raise HTTPException(404, "No title with that id")
    return templates.TemplateResponse(request, "title.html", {"title": t})
