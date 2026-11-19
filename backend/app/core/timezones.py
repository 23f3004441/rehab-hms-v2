"""
Timezone Consistency Layer (Asia/Kolkata / IST & UTC)
Ensures uniform date, time, and timestamp calculation across all server environments.
"""
from datetime import datetime, timezone, date
import os
from zoneinfo import ZoneInfo

# Default to Asia/Kolkata (Indian Standard Time, UTC+05:30)
DEFAULT_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")

try:
    APP_TZ = ZoneInfo(DEFAULT_TIMEZONE)
except Exception:
    APP_TZ = ZoneInfo("Asia/Kolkata")

def get_app_timezone() -> ZoneInfo:
    """Returns the configured application ZoneInfo instance."""
    return APP_TZ

def now_tz() -> datetime:
    """Returns the current timezone-aware datetime in the application timezone."""
    return datetime.now(APP_TZ)

def now_utc() -> datetime:
    """Returns the current timezone-aware datetime in UTC."""
    return datetime.now(timezone.utc)

def now_iso() -> str:
    """Returns an ISO 8601 string with explicit offset (e.g. 2026-11-19T14:30:00+05:30)."""
    return now_tz().isoformat()

def today_str() -> str:
    """Returns today's date formatted as YYYY-MM-DD in the application timezone."""
    return now_tz().date().isoformat()

def to_tz(dt: datetime | None) -> datetime | None:
    """Converts a naive or UTC datetime to application timezone with explicit offset."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        # Assume naive datetime is in application timezone
        return dt.replace(tzinfo=APP_TZ)
    return dt.astimezone(APP_TZ)

def to_utc(dt: datetime | None) -> datetime | None:
    """Converts any datetime to UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=APP_TZ)
    return dt.astimezone(timezone.utc)
