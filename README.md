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
