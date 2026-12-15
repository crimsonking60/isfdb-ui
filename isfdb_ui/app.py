"""FastAPI application entry point: `uvicorn isfdb_ui.app:app --reload`."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from .db import get_engine
from .queries.stats import warm_cache
from .queries.status import get_status
from .web import router as web_router
from .web import templates

@asynccontextmanager
async def lifespan(_app: FastAPI):
    warm_cache()
    yield


app = FastAPI(title="ISFDB browser", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(web_router)


@app.get("/health")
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
