"""Shared pytest configuration and Alembic-backed transactional fixtures for v2."""
from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

V2_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = V2_DIR / "backend"
SCRIPTS_DIR = V2_DIR / "scripts"
for path in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

import app.models  # noqa: E402, F401
from app.db.session import create_db_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from bootstrap import run_bootstrap  # noqa: E402
from create_admin import create_admin_user  # noqa: E402
from tests.factories import (  # noqa: E402, F401
    CSRF_HEADERS,
    api_login,
    book_appointment_api,
    create_branch,
    create_checked_in_patient_with_episode,
    create_patient,
    create_patient_api,
    create_staff,
    create_staff_with_role,
    freeze_utc,
    set_staff_working_hours,
)


def make_alembic_config(db_url: str) -> Config:
    """Build an Alembic Config pointing at v2/backend/alembic.ini and `db_url`."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.fixture(scope="session")
def db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Temporary SQLite database URL for the test session."""
    db_file = tmp_path_factory.mktemp("hospai_v2_db") / "test_v2.db"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture(scope="session")
def db_engine(db_url: str) -> Generator[Engine, None, None]:
    """Build schema exclusively via Alembic migrations in the temporary DB."""
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = db_url
    try:
        cfg = make_alembic_config(db_url)
        command.upgrade(cfg, "head")
        engine = create_db_engine(db_url)
        try:
            yield engine
        finally:
            engine.dispose()
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Provide an isolated transactional SQLAlchemy Session rolled back after each test."""
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, autoflush=False, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture(scope="session")
def migrated_template_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create one Alembic-migrated bootstrapped template SQLite file per test session."""
    tpl_path = tmp_path_factory.mktemp("hospai_v2_tpl") / "template.db"
    url = f"sqlite:///{tpl_path.as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "head")
        engine = create_db_engine(url)
        try:
            with Session(bind=engine) as sess:
                with sess.begin():
                    run_bootstrap(sess)
                    create_admin_user(
                        sess,
                        username="admin",
                        password="AdminPass!123",
                        full_name="System Admin",
                    )
        finally:
            engine.dispose()
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev
    return tpl_path


@pytest.fixture()
def api_env(migrated_template_db: Path, tmp_path: Path) -> Generator[tuple[TestClient, Engine, str], None, None]:
    """Provide an isolated FastAPI TestClient + SQLAlchemy Engine backed by an Alembic-migrated DB copy."""
    db_file = tmp_path / "api_test.db"
    shutil.copy2(migrated_template_db, db_file)
    url = f"sqlite:///{db_file.as_posix()}"
    app = create_app(url)
    with TestClient(app) as client:
        yield client, app.state.engine, url
