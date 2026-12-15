"""HTML pages."""

import math
import re
import time
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .queries import authors, browse, chrono, search, series, stats, status, titles
from .queries.common import TITLE_TYPES



def _status_context(request: Request) -> dict:
    try:
        return {"db_status": status.get_status()}
    except Exception:  # never break a page over the status line
        return {"db_status": None}


templates = Jinja2Templates(
    directory=Path(__file__).parent / "templates", context_processors=[_status_context]
)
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

    # Page numbers to show: first, last, and a window around the current page; None marks a gap.
    shown = sorted({1, pages, *range(max(1, page - 3), min(pages, page + 3) + 1)})
    links: list[dict | None] = []
    for i, p in enumerate(shown):
        if i and p - shown[i - 1] > 1:
            links.append(None)
        links.append({"page": p, "url": url(p), "current": p == page})

    return {
        "page": page,
        "pages": pages,
        "total": total,
        "prev": url(page - 1) if page > 1 else None,
        "next": url(page + 1) if page < pages else None,
        "links": links,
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
    try:
        totals = stats.get_stats()["totals"]
    except Exception:
        totals = None
    return templates.TemplateResponse(request, "index.html", {"popular": _most_viewed(), "totals": totals})


AUTHORS_PAGE_SIZE = 100


@router.get("/authors", response_class=HTMLResponse)
def authors_index(request: Request):
    letters = browse.letter_counts()
    top = max(c["count"] for c in letters) or 1
    return templates.TemplateResponse(
        request,
        "authors_index.html",
        {"letters": [{**c, "pct_of_max": 100 * c["count"] / top} for c in letters],
         "total": sum(c["count"] for c in letters)},
    )


@router.get("/authors/{letter}", response_class=HTMLResponse)
def authors_letter(request: Request, letter: str, page: int = Query(1, ge=1)):
    normalized = browse.normalize_letter(letter)
    if normalized is None:
        raise HTTPException(404, "No such letter")
    if normalized != letter:
        return RedirectResponse(f"/authors/{normalized}", status_code=301)
    letters = browse.letter_counts()
    total = next(c["count"] for c in letters if c["letter"] == normalized)
    pager = _pager(request, page, total, AUTHORS_PAGE_SIZE)
    if page > pager["pages"]:
        raise HTTPException(404, "No such page")
    rows = browse.authors_by_letter(normalized, AUTHORS_PAGE_SIZE, (page - 1) * AUTHORS_PAGE_SIZE)
    return templates.TemplateResponse(
        request,
        "authors_letter.html",
        {"letter": normalized, "letters": letters, "authors": rows, "pager": pager, "total": total},
    )


YEAR_PAGE_SIZE = 100


@router.get("/chronology", response_class=HTMLResponse)
def chronology_index(request: Request):
    all_decades = chrono.decades()
    modern = [d for d in all_decades if d["decade"] >= 1900]
    top = max((d["count"] for d in modern), default=0) or 1
    centuries: dict[int, list] = {}
    for d in all_decades:
        if d["decade"] < 1900:
            centuries.setdefault(d["decade"] // 100 * 100, []).append(d)
    return templates.TemplateResponse(
        request,
        "chrono_index.html",
        {
            "modern": [{**d, "pct_of_max": 100 * d["count"] / top} for d in modern],
            "centuries": sorted(centuries.items(), reverse=True),
        },
    )


@router.get("/chronology/{slug}", response_class=HTMLResponse)
def chronology_period(request: Request, slug: str, type: str | None = None, page: int = Query(1, ge=1)):
    if m := re.fullmatch(r"(\d{1,3}0)s", slug):
        return _decade_page(request, int(m.group(1)))
    if re.fullmatch(r"\d{1,4}", slug) and 1 <= int(slug) <= 2999:
        return _year_page(request, int(slug), type, page)
    raise HTTPException(404, "No such period")


def _decade_page(request: Request, decade: int):
    years = chrono.years_in_decade(decade)
    if not any(y["count"] for y in years):
        raise HTTPException(404, "No titles in that decade")
    top = max(y["count"] for y in years) or 1
    known = {d["decade"] for d in chrono.decades()}
    prev_decade = max((d for d in known if d < decade), default=None)
    next_decade = min((d for d in known if d > decade), default=None)
    return templates.TemplateResponse(
        request,
        "chrono_decade.html",
        {
            "decade": decade,
            "years": [{**y, "pct_of_max": 100 * y["count"] / top} for y in years],
            "total": sum(y["count"] for y in years),
            "prev_decade": prev_decade,
            "next_decade": next_decade,
        },
    )


def _year_page(request: Request, year: int, ttype: str | None, page: int):
    counts = chrono.type_counts(year)
    if not counts:
        raise HTTPException(404, "No titles in that year")
    if ttype is None:
        ttype = next((c["type"] for c in counts if c["type"] == "NOVEL"), counts[0]["type"])
    if ttype not in TITLE_TYPES:
        raise HTTPException(404, "Unknown title type")
    total = next((c["count"] for c in counts if c["type"] == ttype), 0)
    pager = _pager(request, page, total, YEAR_PAGE_SIZE)
    if total and page > pager["pages"]:
        raise HTTPException(404, "No such page")
    # Fetch one title before the page too, to tell whether the first month carries over.
    offset = (page - 1) * YEAR_PAGE_SIZE
    if offset:
        rows = chrono.titles_in_year(year, ttype, YEAR_PAGE_SIZE + 1, offset - 1)
        previous_month, entries = rows[0]["month"], rows[1:]
    else:
        previous_month, entries = None, chrono.titles_in_year(year, ttype, YEAR_PAGE_SIZE, 0)
    # Group by month in query order (Jinja's groupby would sort "00" before "01").
    groups: list[dict] = []
    for e in entries:
        if not groups or groups[-1]["month"] != e["month"]:
            groups.append({
                "month": e["month"],
                "label": MONTH_NAMES.get(e["month"], e["month"]),
                "continued": not groups and e["month"] == previous_month,
                "entries": [],
            })
        groups[-1]["entries"].append(e)
    known = [y for y, n in chrono.year_counts().items() if n]
    return templates.TemplateResponse(
        request,
        "chrono_year.html",
        {
            "year": year,
            "decade": year // 10 * 10,
            "counts": counts,
            "selected_type": ttype,
            "type_label": TITLE_TYPES[ttype][1],
            "total": total,
            "groups": groups,
            "pager": pager,
            "prev_year": max((y for y in known if y < year), default=None),
            "next_year": min((y for y in known if y > year), default=None),
        },
    )


MONTH_NAMES = {
    "00": "Month not known", "01": "January", "02": "February", "03": "March", "04": "April",
    "05": "May", "06": "June", "07": "July", "08": "August", "09": "September",
    "10": "October", "11": "November", "12": "December",
}


@router.get("/stats", response_class=HTMLResponse)
def stats_page(request: Request):
    data = stats.get_stats()
    charts = []
    for key, title, note in (
        ("by_type", "Titles by type", "All titles, including variants and translations."),
        ("by_language", "Titles by language", "All titles, including variants and translations."),
    ):
        rows = data[key]
        top = max((r["count"] for r in rows), default=0) or 1
        total = sum(r["count"] for r in rows) or 1
        charts.append({
            "title": title,
            "note": note,
            "rows": [{**r, "pct_of_max": 100 * r["count"] / top, "share": 100 * r["count"] / total} for r in rows],
        })
    decades = data["by_decade"]
    top = max((r["count"] for r in decades), default=0) or 1
    decades = [{**r, "pct_of_max": 100 * r["count"] / top} for r in decades]
    return templates.TemplateResponse(
        request, "stats.html", {"totals": data["totals"], "charts": charts, "decades": decades}
    )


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
