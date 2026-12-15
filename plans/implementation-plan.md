# Plan: read-only ISFDB browser (authors, series, titles)

## Stack
- Python 3.14 in a venv, FastAPI + uvicorn, server-rendered HTML with Jinja2 templates, minimal CSS, no SPA build step.
- SQLAlchemy Core (raw SQL via `text()`, connection pool, no ORM) with the PyMySQL driver against MariaDB 11.8 on 127.0.0.1:3307, database `isfdb`.
- Dependencies in `pyproject.toml`; pytest for tests; `nh3` to sanitize notes HTML.
- Connection settings in `.env` (git-ignored); `.env.example` without the password.
- Every query is a parameterized SELECT; later add a dedicated read-only DB user instead of root.

## Data model used (checked against the live schema)
- `authors`; `pseudonyms` (author_id ↔ pseudonym) for "used as alternate name" links.
- `titles`; `canonical_author` joins titles to authors (ca_status 1 = author, 2 = review subject, 3 = interviewee).
- `title_parent` > 0 marks variants or translations of a parent title; group them under the parent.
- `series` with `series_parent` for the sub-series tree; titles sorted by `title_seriesnum` / `title_seriesnum_2`.
- `notes` holds HTML for notes and synopses: sanitize it before rendering.
- Search: titles have a FULLTEXT index; authors and series only have prefix indexes, so use prefix `LIKE 'x%'` for those.

## Pages
- `/`: one search box with results grouped into Authors, Series and Titles, plus links to the most-viewed authors.
- `/author/:id`: bio fields, pseudonyms both ways, works grouped by type (novels, short fiction, collections, …) and sorted by date, with variants folded under their parent.
- `/series/:id`: breadcrumb of parent series, sub-series, then ordered titles with authors and years.
- `/title/:id`: type, date, length, language, series and position, authors, notes/synopsis, and variants/translations.
- Pagination on long lists (authors with thousands of titles); 404 page for unknown ids.

## REST API (read-only, for lookups from other apps)
- GET-only JSON endpoints under `/api/v1`, served by the same FastAPI app.
- `/api/v1/authors/{id}`, `/api/v1/series/{id}`, `/api/v1/titles/{id}`: the same data as the pages, with ids for related records.
- `/api/v1/authors/{id}/titles` and `/api/v1/series/{id}/titles`: paginated with `limit`/`offset`.
- `/api/v1/search?q=&type=author|series|title`: compact matches (id, name, year).
- Pydantic response models; FastAPI's OpenAPI docs at `/api/docs`.
- The HTML pages and the API share one query layer, so they can't drift apart.
- Errors as JSON (`404` for unknown ids, `422` for bad parameters); `limit` capped at 100.
- CORS off by default, with allowed origins set in `.env`; no authentication or rate limiting (personal use only).

## Steps
1. Scaffold the project (pyproject.toml, venv, FastAPI app, settings from `.env`, DB engine, health route).
2. Query module per entity, with a few pytest tests run against the local DB.
3. Templates and layout; the author, title and series pages.
4. Search page and the result ranking.
5. REST API endpoints and response models, with pytest tests using FastAPI's TestClient. (Done; also `/api/v1/status`, `exact` search, `page_url`.)
6. Sanitize notes HTML, add a timeout to each query, check speed of the slowest queries with EXPLAIN.
7. README with how to run it and API examples (`uvicorn isfdb_ui.app:app --reload`).

## Later phases (out of scope for now)
- Publications, awards and cover images, in both the pages and the API.

