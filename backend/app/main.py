"""FastAPI application: /api routes plus the built React app on one origin.

Run locally:   uvicorn app.main:app --reload --port 8000   (from backend/)
Container:     uvicorn app.main:app --host 0.0.0.0 --port $PORT
"""

import csv
import io
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Path as PathParam, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import repository
from .auth import UNSAFE_METHODS
from .config import load_settings
from .db import dispose_engine, get_connection, get_engine, init_engine
from .filters import SearchFilters
from .routers import auth as auth_routes
from .routers import contact as contact_routes
from .routers import review as review_routes
from .routers import submissions as submission_routes

log = logging.getLogger("redb.api")
EXPORT_COLUMNS = ("dataset", "material_id", "formula", "elements", "crystal_system",
                  "space_group", "representative_structure", "k1_J_m3", "k1_temperature_K",
                  "best_grade", "measurement_count", "usable_count", "structure_count")


def create_app(settings=None, connect=True):
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app):
        if connect:
            init_engine(settings)  # Lazy: no connection is opened until a request.
        yield
        if connect:
            dispose_engine()

    app = FastAPI(
        title="RareEarth synthetic demo API",
        description="All records are SYNTHETIC DEMONSTRATION DATA. Values, structures, "
                    "grades, and references are fictional; reference IDs are not DOIs.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    # ---- Cross-site write guard (#8) ----
    # Browsers send Origin on cross-origin writes. Reject any /api write whose
    # Origin host differs from the Host it was sent to, before routing. This
    # covers login and registration, which have no session (and so no CSRF
    # token) yet. Clients without Origin (curl, server-to-server) are not CSRF
    # vectors and pass through to the normal session and CSRF checks.
    @app.middleware("http")
    async def same_origin_writes(request, call_next):
        if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin is not None and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail": "Cross-site request rejected"}, status_code=403)
        return await call_next(request)

    # ---- Errors: every error body is {"detail": "<string>"} ----
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse({"detail": detail}, status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"detail": _validation_message(exc.errors())}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        # Log the class only: driver messages can include connection details.
        log.error("Database error on %s: %s", request.url.path, type(exc).__name__)
        return JSONResponse({"detail": "Database unavailable"}, status_code=503)

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    # ---- Health (Cloud Run reserves some paths ending in "z", so no /healthz) ----
    @app.get("/api/health/live", tags=["health"])
    def live():
        return {"status": "ok"}

    @app.get("/api/health/ready", tags=["health"])
    def ready():
        try:
            with get_engine().connect() as connection:
                problems = repository.readiness(connection)
        except SQLAlchemyError as exc:
            log.error("Readiness database error: %s", type(exc).__name__)
            problems = ["database unreachable"]
        if problems:
            return JSONResponse({"detail": "Not ready: " + "; ".join(problems)}, status_code=503)
        return {"status": "ready"}

    # ---- Catalog read API (#6 search/stats/export, #7 details) ----
    def search_filters(request: Request) -> SearchFilters:
        raw = dict(request.query_params)
        try:
            return SearchFilters(**raw)
        except ValidationError as exc:
            raise RequestValidationError(exc.errors()) from None

    @app.get("/api/stats", tags=["catalog"])
    def get_stats(connection=Depends(get_connection)):
        return repository.stats(connection, settings.cache_seconds)

    @app.get("/api/materials", tags=["catalog"])
    def get_materials(filters: SearchFilters = Depends(search_filters),
                      connection=Depends(get_connection)):
        return repository.search(connection, filters)

    @app.get("/api/materials/export.csv", tags=["catalog"])
    def export_csv(filters: SearchFilters = Depends(search_filters),
                   connection=Depends(get_connection)):
        items = repository.search(connection, filters, paginate=False)["items"]
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(EXPORT_COLUMNS)
        for item in items:
            writer.writerow(_export_row(item))
        return StreamingResponse(
            iter([buffer.getvalue()]), media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="redb-synthetic-materials.csv"'})

    @app.get("/api/materials/export.json", tags=["catalog"])
    def export_json(filters: SearchFilters = Depends(search_filters),
                    connection=Depends(get_connection)):
        result = repository.search(connection, filters, paginate=False)
        return JSONResponse(
            {"dataset": repository.DATASET_LABEL, "synthetic": True,
             "filters": filters.model_dump(exclude={"page", "page_size"}),
             "total": result["total"], "items": result["items"]},
            headers={"Content-Disposition": 'attachment; filename="redb-synthetic-materials.json"'})

    @app.get("/api/materials/{material_id}", tags=["catalog"])
    def get_material(material_id: str = PathParam(..., max_length=32),
                     connection=Depends(get_connection)):
        detail = repository.material_detail(connection, material_id)
        if detail is None:
            raise HTTPException(404, f"Material {material_id} not found")
        return detail

    # ---- Accounts, submissions, review, and contact (#8-#10, #22) ----
    # Routers must be included before the /api catch-all below. The curator
    # message routes must come before the review router: its GET /api/review/{id}
    # would otherwise take "messages" as a submission ID.
    app.include_router(auth_routes.router)
    app.include_router(submission_routes.router)
    app.include_router(contact_routes.router)
    app.include_router(contact_routes.curator_router)
    app.include_router(review_routes.router)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    def api_not_found(rest: str):
        raise HTTPException(404, "Not found")

    _mount_frontend(app, Path(settings.static_dir))
    return app


def _validation_message(errors):
    parts = []
    for error in errors:
        location = ".".join(str(p) for p in error.get("loc", ()) if p not in ("query", "path"))
        message = error.get("msg", "Invalid value").removeprefix("Value error, ")
        parts.append(f"{location}: {message}" if location else message)
    return "; ".join(parts) or "Invalid request"


def _export_row(item):
    return (repository.DATASET_LABEL, item["_id"], item["formula"], " ".join(item["elements"]),
            item["crystal_system"] or "", item["space_group"] or "", item["structure_id"] or "",
            "" if item["k1"] is None else item["k1"],
            "" if item["temperature"] is None else item["temperature"],
            item["grade"] or "", item["measurement_count"], item["usable_count"],
            item["structure_count"])


def _mount_frontend(app, static_dir):
    """Serve frontend/dist with SPA fallback; skipped if the build is absent."""
    index = static_dir / "index.html"
    if not index.is_file():
        log.warning("Frontend build not found at %s; serving API only", static_dir)
        return
    root = static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)


app = create_app()
