"""
Main FastAPI Application Entrypoint
Configures application lifecycle, CORS, security headers, exception handlers, and API routers.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from .api import api_router
from .core.config import settings
from .core.database import factory, init_db, make_engine

def create_app(engine=None):
    """Application factory for FastAPI server."""
    engine = engine or make_engine()
    sessions = factory(engine)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        """
        Server Lifespan Context Manager:
        Automatically creates tables and seeds default centre data upon startup.
        Safe and idempotent for both development and production.
        """
        init_db(engine)
        yield

    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    app.state.engine = engine
    app.state.sessions = sessions

    # -------------------------------------------------------------------------
    # CORS Middleware (permits Vite+React frontend communication)
    # -------------------------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS if not settings.is_production else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # -------------------------------------------------------------------------
    # Security Headers Middleware
    # -------------------------------------------------------------------------
    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'"
        )
        if request.url.path.startswith("/api") or request.url.path.endswith(".js") or request.url.path.endswith(".css") or request.url.path == "/":
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    # -------------------------------------------------------------------------
    # Exception Handlers
    # -------------------------------------------------------------------------
    @app.exception_handler(IntegrityError)
    async def integrity_conflict_handler(request: Request, exc: IntegrityError):
        return JSONResponse(
            {"detail": "This operation conflicts with an existing record. Refresh and retry."},
            status_code=409,
        )

    # -------------------------------------------------------------------------
    # Include Clean Domain Routers under /api
    # -------------------------------------------------------------------------
    app.include_router(api_router)

    # -------------------------------------------------------------------------
    # Frontend Static Distribution Mount
    # -------------------------------------------------------------------------
    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if not frontend_dir.exists():
        frontend_dir = Path(__file__).resolve().parents[2].parent / "frontend"

    dist_dir = frontend_dir / "dist"
    if dist_dir.exists() and (dist_dir / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist_dir / "assets"), name="assets")
        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(dist_dir / "index.html")
    elif frontend_dir.exists():
        app.mount("/assets", StaticFiles(directory=frontend_dir), name="assets")
        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(frontend_dir / "index.html")

    return app

# Top-level ASGI application instance for direct uvicorn execution
app = create_app()
