"""FastAPI application entry point: `uvicorn isfdb_ui.app:app --reload`."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.routes import router as api_router
from .config import get_settings
from .db import get_engine
from .queries.stats import warm_cache
from .queries.status import get_status
from .web import router as web_router
from .web import templates

@asynccontextmanager
async def lifespan(_app: FastAPI):
    warm_cache()
    yield


API_DESCRIPTION = """
Read-only lookups in a local copy of the [Internet Speculative Fiction Database](https://www.isfdb.org/).

* Text is Unicode; notes and synopses are sanitized HTML with absolute links.
* Dates are as precise as ISFDB knows them: `YYYY`, `YYYY-MM` or `YYYY-MM-DD`.
  `date_status` says why a date is missing (`unknown`, `unpublished` or `forthcoming`).
* Lists are paged with `limit` (at most 100) and `offset`, and report the `total`.
* Unknown ids give `404`, bad parameters `422`, both with a JSON `detail`.
"""

app = FastAPI(
    title="ISFDB browser API",
    version="1",
    description=API_DESCRIPTION,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(web_router, include_in_schema=False)
app.include_router(api_router)

if get_settings().cors_origins:
    from fastapi.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware, allow_origins=list(get_settings().cors_origins), allow_methods=["GET"], allow_headers=["*"]
    )


@app.get("/health", include_in_schema=False)
def health():
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    s = get_status()
    return {
        "status": "stale" if s["stale"] else "ok",
        "imported_at": s["imported_at"].isoformat() if s["imported_at"] else None,
        "data_as_of": s["data_as_of"].isoformat() if s["data_as_of"] else None,
        "import_age_days": s["import_age_days"],
        "max_age_days": s["max_age_days"],
    }


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return templates.TemplateResponse(
        request,
        "error.html",
        {"status": exc.status_code, "message": exc.detail if exc.status_code == 404 else "Something went wrong."},
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.errors()}, status_code=422)
    # A malformed id or parameter in a page URL: treat it as a page that doesn't exist.
    return templates.TemplateResponse(
        request, "error.html", {"status": 404, "message": "That page doesn't exist."}, status_code=404
    )
