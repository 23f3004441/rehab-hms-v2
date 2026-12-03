"""Application configuration and time/cookie helpers for HosPAI Rehab v2."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_ROOT = V2_ROOT / "frontend"
DEFAULT_SQLITE_PATH = V2_ROOT / "hospai_v2.db"

SESSION_COOKIE_NAME = "hospai_session"
SESSION_TTL_HOURS = 12
LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 8
BREAK_GLASS_MINUTES = 30
CSRF_HEADER_NAME = "X-Requested-With"
CSRF_HEADER_VALUE = "hospai"


def get_database_url() -> str:
    """Return DATABASE_URL if set, otherwise the default v2 SQLite file URL."""
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"


def get_cookie_secure() -> bool:
    """Return whether session cookies require HTTPS (configurable via HOSPAI_COOKIE_SECURE)."""
    raw = os.getenv("HOSPAI_COOKIE_SECURE", "false").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Attach UTC tzinfo when SQLite returns naive datetimes from DateTime(timezone=True)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
