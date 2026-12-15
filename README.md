# isfdb-ui

A read-only web browser for a local copy of the [ISFDB](https://www.isfdb.org/) database:
authors, series and titles, with search.

## Requirements

- Python 3.12 or newer
- The ISFDB database loaded into MariaDB/MySQL (by default on `127.0.0.1:3307`, database `isfdb`)

## Setup

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env   # then fill in ISFDB_DB_PASSWORD
```

## Run

```sh
.venv/bin/uvicorn isfdb_ui.app:app --reload
```

Then open http://127.0.0.1:8000.

To reach it from other machines on the network (e.g. http://lavos.local:8765/):

```sh
.venv/bin/python -m isfdb_ui --host :: --port 8765
```

`--host ::` listens on all IPv4 and IPv6 addresses. Plain `uvicorn --host ::` only accepts IPv6, which
breaks for clients that resolve the `.local` name to an IPv4 address. Host and port can also be set
with `ISFDB_HOST` and `ISFDB_PORT`.

## Pages

- `/` start page with the most-viewed authors
- `/search?q=…&kind=all|author|series|title`
- `/author/{id}`, plus `?type=NOVEL` (or another title type) for the full, paginated list
- `/series/{id}`
- `/title/{id}`
- `/author/name/{name}` and `/series/name/{name}` redirect to the record with that exact name (used by links in notes)
- `/health`

## Docker

```sh
docker build -t isfdb-ui .
```

The container listens on port 8765 and reads its database settings from the environment
(the same `ISFDB_*` variables as `.env`). Set `TZ` so the import time shows in your time zone.

If the database runs in a container on the same Docker network (here the `isfdb` container on
`compose_default`), connect to it by name on its internal port:

```sh
docker run -d --name isfdb-ui --restart unless-stopped \
  --network compose_default -p 8765:8765 \
  --env-file .env -e ISFDB_DB_HOST=isfdb -e ISFDB_DB_PORT=3306 -e TZ=Europe/Oslo \
  isfdb-ui
```

Or with `compose.yaml` in this repo, which runs the released image from ghcr.io (see Releases):
`docker compose up -d`. Set `ISFDB_UI_TAG` to pin a version and `ISFDB_UI_PORT` to change the port.

Or add a service to the compose file next to the database:

```yaml
  isfdb-ui:
    image: isfdb-ui
    restart: unless-stopped
    ports: ["8765:8765"]
    env_file: /path/to/isfdb-ui/.env
    environment:
      ISFDB_DB_HOST: isfdb
      ISFDB_DB_PORT: "3306"
      TZ: Europe/Oslo
    depends_on: [isfdb]
```

A database on the host instead is reachable with
`--add-host=host.docker.internal:host-gateway -e ISFDB_DB_HOST=host.docker.internal`.
The image has a health check against `/health`, which fails when the database can't be reached.
`.env` is not copied into the image.

## Releases

Every push to `main` that changes more than documentation (`*.md`, `plans/`) makes a release, via
`.github/workflows/release.yml`. It runs the tests, then pushes the image to the GitHub Container Registry and
creates a GitHub release `vMAJOR.MINOR.N`, where `N` is the workflow's run number and `MAJOR.MINOR`
comes from `pyproject.toml`. The image is tagged with the version, `latest` and `sha-<commit>`:

```sh
docker pull ghcr.io/crimsonking60/isfdb-ui:latest
```

The repository is private, so the image is too: log in first with
`docker login ghcr.io -u crimsonking60` and a personal access token with `read:packages`.

Pull requests run the tests and a test build of the image (`.github/workflows/test.yml`). CI has no
ISFDB database, so the tests that need one are skipped there; run the full suite locally.

## API

A read-only JSON API lives under `/api/v1`, with interactive Swagger docs at
[`/api/docs`](http://lavos.local:8765/api/docs) and the OpenAPI spec at `/api/openapi.json`.
No authentication; it is for personal use on the local network.

| Endpoint | Returns |
|---|---|
| `GET /api/v1/authors/{id}` | Author details, alternate names, links, title counts per type, series tree |
| `GET /api/v1/authors/{id}/titles?type=&limit=&offset=` | The author's bibliography, oldest first, paged |
| `GET /api/v1/series/{id}` | Series details, parent series, sub-series |
| `GET /api/v1/series/{id}/titles?limit=&offset=` | Titles in series order, paged |
| `GET /api/v1/titles/{id}` | Title details, variants, notes, links |
| `GET /api/v1/search?q=&type=author\|series\|title&exact=&limit=` | Matches, ranked like the search page |
| `GET /api/v1/status` | Import time and whether the data is stale |

```sh
curl -s 'http://lavos.local:8765/api/v1/search?q=Saki&type=author&exact=true'
# {"query":"Saki","authors":[{"id":1204,"name":"Saki","born":1870,"died":1916}]}

curl -s 'http://lavos.local:8765/api/v1/authors/30/titles?type=NOVEL&limit=2'
# {"total":...,"limit":2,"offset":0,"items":[{"id":...,"title":...,"date":"1956","year":1956,...}]}
```

- Dates are `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, as precise as ISFDB knows them. When a date is
  missing, `date_status` says why: `unknown`, `unpublished` or `forthcoming`.
- Notes and synopses are sanitized HTML; their links are absolute URLs to this site.
- Each record has a `page_url` pointing to its HTML page.
- Lists return `{"total", "limit", "offset", "items"}`; `limit` is at most 100.
- Errors are JSON: `404` for an unknown id, `422` for a bad parameter.
- To let browser JavaScript on other sites call the API, list their origins in
  `ISFDB_CORS_ORIGINS` in `.env` (comma separated). Empty means CORS is off.

## Tests

```sh
.venv/bin/pytest
```

The query and page tests run against the local database and are skipped when it can't be reached.

## Notes on the data

- Text columns are latin1; other characters are stored as HTML entities (`&#268;`). The query layer
  unescapes them for display and escapes search input the same way.
- Dates can be partial (`1969-03-00`); `0000-00-00` means unknown and `8888-00-00` unpublished.
- Notes contain HTML and wiki-style templates (`{{A|Name}}`, `{{BREAK}}`). They are expanded and then
  sanitized with `nh3` before display.

## Data freshness

Every page footer shows two dates:

- **Data as of**: the newest verification recorded in the data, i.e. roughly when the imported ISFDB
  backup was made.
- **Imported**: the last time any table in the database was written (from `information_schema`), i.e.
  when the import job last ran.

If the last import is older than `ISFDB_IMPORT_MAX_AGE_DAYS` (default 8: the weekly job plus a day of
grace), a warning banner appears on every page and `/health` reports `"status": "stale"`, so a monitor
can check that too:

```sh
curl -s http://lavos.local:8765/health
# {"status":"ok","imported_at":"2026-12-14T22:35:12+01:00","data_as_of":"2026-12-12T07:53:06",...}
```

The values are cached for 10 minutes.
