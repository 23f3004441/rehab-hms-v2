"""Password hashing, session token hashing, and CSRF verification."""
from __future__ import annotations

import hashlib
import secrets
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request, status

from app.core.config import CSRF_HEADER_NAME, CSRF_HEADER_VALUE
from app.core.errors import AppError

_PH = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2."""
    return _PH.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _PH.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if password hash parameters should be upgraded."""
    try:
        return _PH.check_needs_rehash(password_hash)
    except Exception:
        return False


def generate_session_token() -> str:
    """Generate a high-entropy URL-safe session token (>= 32 bytes)."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Hash a raw session token with SHA-256 before persistence/lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_temporary_password() -> str:
    """Generate a one-time temporary password >= 12 characters."""
    return secrets.token_urlsafe(12)


async def enforce_csrf(request: Request) -> None:
    """Reject state-changing requests without X-Requested-With: hospai and same-origin Origin/Referer."""
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return

    header_val = request.headers.get(CSRF_HEADER_NAME, "")
    if header_val != CSRF_HEADER_VALUE:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "CSRF_FAILED",
            f"Missing or invalid {CSRF_HEADER_NAME} header",
        )

    host_header = request.headers.get("host", "")
    expected_scheme = request.url.scheme.lower()
    expected_netloc = (host_header or request.url.netloc).lower()

    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    candidate = origin if origin is not None else referer
    if not candidate or candidate.strip().lower() == "null":
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "CSRF_FAILED",
            "Missing same-origin Origin or Referer header",
        )

    parsed = urlparse(candidate)
    if parsed.scheme.lower() != expected_scheme or parsed.netloc.lower() != expected_netloc:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "CSRF_FAILED",
            "Cross-origin request rejected",
        )
