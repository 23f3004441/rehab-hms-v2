"""FastAPI entrypoint for HosPAI Rehab v2 API and static vanilla-JS frontend."""
from __future__ import annotations

import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

from app.core.config import FRONTEND_ROOT
from app.core.errors import register_exception_handlers
from app.db.alembic_guard import verify_database_at_head
from app.db.session import create_db_engine, create_session_factory
from app.routers import admin_catalogues, admin_roles, admin_staff, audit, auth, enquiries, patients, settings


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the FastAPI application with strict Alembic head verification at startup."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        engine = create_db_engine(database_url)
        verify_database_at_head(engine)
        application.state.engine = engine
        application.state.session_factory = create_session_factory(engine)
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="HosPAI Rehab v2", version="2.0.0", lifespan=lifespan)
    register_exception_handlers(application)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth.router)
    application.include_router(audit.router)
    application.include_router(settings.router)
    application.include_router(admin_staff.router)
    application.include_router(admin_roles.router)
    application.include_router(admin_catalogues.router)
    application.include_router(patients.router)
    application.include_router(enquiries.router)

    if FRONTEND_ROOT.exists():
        application.mount("/", StaticFiles(directory=str(FRONTEND_ROOT), html=True), name="frontend")

    return application


app = create_app()
