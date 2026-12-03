"""Standardized error responses and FastAPI exception handlers."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Domain or HTTP error serialized into the canonical {"error": {...}} body."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra
        super().__init__(message)


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build standard JSON error response."""
    body: dict[str, Any] = {"code": code, "message": message}
    if extra:
        body.update(extra)
    return JSONResponse(
        status_code=status_code,
        content={"error": body},
    )


def _humanize_pydantic_error(err: dict[str, Any]) -> str:
    err_type = str(err.get("type", ""))
    raw_msg = str(err.get("msg", "Invalid value"))
    if raw_msg.startswith("Value error, "):
        return raw_msg[len("Value error, "):]
    if err_type == "missing":
        return "This field is required."
    if err_type == "extra_forbidden":
        return "Unexpected field is not allowed."
    if "int" in err_type:
        return "Enter a valid whole number."
    if "date" in err_type:
        return "Enter a valid calendar date (YYYY-MM-DD)."
    if "decimal" in err_type or "float" in err_type:
        return "Enter a valid number."
    if "enum" in err_type:
        return "Select one of the allowed options."
    if err_type == "string_too_short":
        return "Value is too short."
    if err_type == "string_too_long":
        return "Value is too long."
    if err_type == "greater_than_equal":
        return "Value is below the allowed minimum."
    if err_type == "less_than_equal":
        return "Value is above the allowed maximum."
    return raw_msg


def register_exception_handlers(app: FastAPI) -> None:
    """Attach canonical error handlers so all errors return {"error": {"code", "message"}}."""

    @app.exception_handler(AppError)
    async def _handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, extra=exc.extra)

    @app.exception_handler(HTTPException)
    async def _handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        code = f"HTTP_{exc.status_code}"
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return error_response(exc.status_code, code, detail)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc_parts = [str(x) for x in err.get("loc", ()) if x not in ("body", "query", "path")]
            key = ".".join(loc_parts) if loc_parts else "request"
            if key not in fields:
                fields[key] = _humanize_pydantic_error(err)
        return error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Please correct the highlighted fields.",
            extra={"fields": fields},
        )
