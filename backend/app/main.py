"""
Main FastAPI Application Entrypoint
Configures application lifecycle, security headers, exception handlers, API routers and the web UI.
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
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
        # Background WhatsApp dispatcher (queued messages never block registration).
        # Disabled in tests and when WHATSAPP_DISPATCHER=off; it idles until WhatsApp is configured.
        dispatcher = None
        if not settings.is_test and os.getenv('WHATSAPP_DISPATCHER', 'on').lower() != 'off':
            from .messaging import Dispatcher
            dispatcher = Dispatcher(sessions)
            dispatcher.start()

        # Automated daily point-in-time disaster recovery backup scheduler
        backup_scheduler = None
        if not settings.is_test and os.getenv('AUTOMATED_BACKUPS_ENABLED', 'true').lower() != 'false':
            from .core.backup import BackupScheduler
            backup_scheduler = BackupScheduler()
            backup_scheduler.start()

        yield
        if dispatcher:
            dispatcher.stop()
        if backup_scheduler:
            backup_scheduler.stop()

    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    app.state.engine = engine
    sessions = sessions
    app.state.sessions = sessions

    # -------------------------------------------------------------------------
    # Reverse Proxy & Proxy Headers Middleware (Nginx / Caddy / Cloudflare / ALB)
    # Unpacks X-Forwarded-Proto, X-Forwarded-For, and X-Forwarded-Host accurately
    # -------------------------------------------------------------------------
    try:
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
        trusted_hosts = os.getenv("FORWARDED_ALLOW_IPS", "*").split(",")
        trusted_hosts = [h.strip() for h in trusted_hosts if h.strip()]
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted_hosts)
    except Exception:
        pass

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
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'"
        )

        is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        if is_https or settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

        if request.url.path.startswith("/api") or request.url.path.startswith("/assets") or request.url.path.endswith((".js", ".css", ".html")) or request.url.path == "/":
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

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        import traceback
        traceback.print_exc()
        return JSONResponse(
            {"detail": f"Server error: {str(exc)}"},
            status_code=500,
        )

    # -------------------------------------------------------------------------
    # Include Clean Domain Routers under /api
    # -------------------------------------------------------------------------
    app.include_router(api_router)

    from .api.routes.patient_qr import verify_patient_view
    app.get("/verify/{patient_id}", include_in_schema=False)(verify_patient_view)

    # -------------------------------------------------------------------------
    # Web UI (plain HTML/JS/CSS served from /frontend)
    # -------------------------------------------------------------------------
    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if not frontend_dir.exists():
        frontend_dir = Path(__file__).resolve().parents[2].parent / "frontend"

    if frontend_dir.exists():
        app.mount("/assets", StaticFiles(directory=frontend_dir), name="assets")
        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(frontend_dir / "index.html")

    return app

# Top-level ASGI application instance for direct uvicorn execution
app = create_app()
