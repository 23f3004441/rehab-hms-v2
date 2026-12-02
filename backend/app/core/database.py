"""Database connection layer and startup Alembic schema verification."""
from __future__ import annotations

import os
from pathlib import Path
import sys

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from .config import settings


def _attach_sqlite_fk_pragma(engine, enable_fk: bool) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute(f"PRAGMA foreign_keys = {'ON' if enable_fk else 'OFF'}")
        cursor.close()


def make_engine(url: str | None = None, foreign_keys: bool | None = None):
    """Creates and configures the SQLAlchemy engine with SQLite FK enforcement or QueuePool for PostgreSQL."""
    db_url = url or settings.DATABASE_URL
    if not db_url:
        db_url = settings.DATABASE_URL

    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)

    if not db_url.startswith("postgresql"):
        if db_url.startswith("sqlite"):
            from sqlalchemy.pool import StaticPool

            engine = create_engine(
                db_url,
                poolclass=StaticPool,
                connect_args={"check_same_thread": False},
            )
            enable_fk = settings.sqlite_foreign_keys_enabled(db_url) if foreign_keys is None else foreign_keys
            _attach_sqlite_fk_pragma(engine, enable_fk)
            return engine
        raise RuntimeError(f"Unsupported database URL: {db_url}")

    from sqlalchemy.pool import QueuePool

    pool_size = int(os.getenv("DB_POOL_SIZE", "20"))
    max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "10"))
    return create_engine(
        db_url,
        poolclass=QueuePool,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True,
    )


def factory(engine):
    """Creates a thread-safe sessionmaker factory."""
    return sessionmaker(bind=engine, expire_on_commit=False)


def check_alembic_head(engine) -> str:
    """Verify the database is at Alembic head; exit with a clear migration command if not."""
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    repo_root = Path(__file__).resolve().parents[3]
    cfg = Config(str(repo_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(repo_root / "alembic"))
    expected_head = ScriptDirectory.from_config(cfg).get_current_head()

    with engine.connect() as conn:
        current_rev = MigrationContext.configure(conn).get_current_revision()

    if current_rev != expected_head:
        cmd = "python scripts/migrate_db.py --db hospai.db --backup-dir backups"
        msg = (
            f"Database schema is not at Alembic head "
            f"(current={current_rev or 'untracked/empty'}, expected={expected_head}). "
            f"Automatic DDL and startup seeding are disabled. "
            f"Run '{cmd}' (or 'alembic upgrade head') first."
        )
        print(msg, file=sys.stderr)
        raise RuntimeError(msg)

    return str(expected_head)


def init_db(engine) -> None:
    """Verify database schema is at Alembic head on startup (no DDL, no automatic seeding)."""
    check_alembic_head(engine)
