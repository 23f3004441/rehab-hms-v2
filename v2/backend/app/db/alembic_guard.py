"""Startup database schema version guard against Alembic head."""
from __future__ import annotations

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from app.core.config import BACKEND_ROOT


def verify_database_at_head(engine: Engine) -> None:
    """Refuse startup if the connected database is not at the Alembic head revision."""
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    script = ScriptDirectory.from_config(alembic_cfg)
    expected_heads = set(script.get_heads())

    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        current_heads = set(context.get_current_heads())

    if current_heads != expected_heads:
        raise RuntimeError(
            f"Database schema mismatch: current heads {sorted(current_heads)} != expected heads {sorted(expected_heads)}. "
            "Run 'alembic -c alembic.ini upgrade head' before starting the server."
        )
