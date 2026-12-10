"""FastAPI entrypoint for HosPAI Rehab v2 API and static vanilla-JS frontend."""
from __future__ import annotations

import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.staticfiles import StaticFiles

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

from app.core.config import FRONTEND_ROOT
from app.core.errors import error_response, register_exception_handlers
from app.core.validation import MAX_REQUEST_BODY_BYTES
from app.db.alembic_guard import verify_database_at_head
from app.db.session import create_db_engine, create_session_factory
from app.routers import admin_catalogues, admin_roles, admin_staff, audit, auth, billing, calendar, enquiries, followups, hr_ops, hr_schedule, lab, patients, pharmacy, reports, settings, validation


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

    @application.middleware("http")
    async def _enforce_max_request_body(request: Request, call_next):
        content_len = request.headers.get("content-length")
        if content_len is not None:
            try:
                if int(content_len) > MAX_REQUEST_BODY_BYTES:
                    return error_response(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        "PAYLOAD_TOO_LARGE",
                        "Request body exceeds 1 MB limit.",
                    )
            except ValueError:
                return error_response(
                    status.HTTP_400_BAD_REQUEST,
                    "INVALID_CONTENT_LENGTH",
                    "Invalid Content-Length header.",
                )
        if request.method in {"POST", "PUT", "PATCH"}:
            total_bytes = 0
            chunks: list[bytes] = []
            async for chunk in request.stream():
                total_bytes += len(chunk)
                if total_bytes > MAX_REQUEST_BODY_BYTES:
                    return error_response(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        "PAYLOAD_TOO_LARGE",
                        "Request body exceeds 1 MB limit.",
                    )
                chunks.append(chunk)
            request._body = b"".join(chunks)
        return await call_next(request)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth.router)
    application.include_router(validation.router)
    application.include_router(audit.router)
    application.include_router(settings.router)
    application.include_router(admin_staff.router)
    application.include_router(admin_roles.router)
    application.include_router(admin_catalogues.router)
    application.include_router(patients.router)
    application.include_router(enquiries.router)
    application.include_router(calendar.router)
    application.include_router(followups.router)
    application.include_router(hr_schedule.router)
    application.include_router(billing.router)
    application.include_router(pharmacy.router)
    application.include_router(lab.router)
    application.include_router(hr_ops.router)
    application.include_router(reports.router)

    if FRONTEND_ROOT.exists():
        application.mount("/", StaticFiles(directory=str(FRONTEND_ROOT), html=True), name="frontend")

    return application


app = create_app()
