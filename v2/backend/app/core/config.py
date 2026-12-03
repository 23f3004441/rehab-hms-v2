"""Application configuration for HosPAI Rehab v2."""
from __future__ import annotations

import os
from pathlib import Path

V2_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = V2_ROOT / "hospai_v2.db"


def get_database_url() -> str:
    """Return DATABASE_URL if set, otherwise the default v2 SQLite file URL."""
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
