"""Shared pytest configuration and Alembic-backed transactional fixtures for v2."""
from __future__ import annotations

import os
import secrets
import shutil
import sys
from collections.abc import Generator
from datetime import date, datetime, timezone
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
from app.db.codes import CODE_PREFIXES, next_code  # noqa: E402
from app.db.session import create_db_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.foundation import Branch, Staff  # noqa: E402
from app.models.patients import Patient  # noqa: E402
from bootstrap import run_bootstrap  # noqa: E402
from create_admin import create_admin_user  # noqa: E402

CSRF_HEADERS: dict[str, str] = {
    "X-Requested-With": "hospai",
    "Origin": "http://testserver",
}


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


def create_branch(session: Session, name: str = "Test Branch") -> Branch:
    branch = Branch(
        code=next_code(session, CODE_PREFIXES["branch"]),
        name=name,
        timezone="Asia/Kolkata",
        is_active=True,
    )
    session.add(branch)
    session.flush()
    return branch


def create_staff(session: Session, full_name: str = "Dr. Test Clinician") -> Staff:
    staff = Staff(
        code=next_code(session, CODE_PREFIXES["staff"]),
        full_name=full_name,
        status="active",
    )
    session.add(staff)
    session.flush()
    return staff


def create_patient(
    session: Session,
    branch_id: int,
    staff_id: int | None = None,
    *,
    full_name: str = "Rohan Sharma",
    id_type_value: str | None = "Aadhaar",
    id_number_norm: str | None = None,
    no_id_basis: str | None = None,
    dedupe_key: str | None = None,
    qr_token: str | None = None,
) -> Patient:
    if id_number_norm is None and no_id_basis is None:
        id_number_norm = f"{secrets.randbelow(900000000000) + 100000000000:012d}"
    patient = Patient(
        code=next_code(session, CODE_PREFIXES["patient"]),
        full_name=full_name,
        date_of_birth=date(1990, 5, 14),
        sex="male",
        phone="9876543210",
        home_branch_id=branch_id,
        id_type_value=id_type_value,
        id_number=id_number_norm,
        id_number_norm=id_number_norm,
        no_id_basis=no_id_basis,
        dedupe_key=dedupe_key,
        qr_token=qr_token or secrets.token_urlsafe(32),
        status="active",
        registered_at=datetime.now(timezone.utc),
        registered_by_staff_id=staff_id,
        created_by_staff_id=staff_id,
        updated_by_staff_id=staff_id,
    )
    session.add(patient)
    session.flush()
    return patient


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


def api_login(client: TestClient, username: str = "admin", password: str = "AdminPass!123"):
    """Helper to sign into a TestClient using valid CSRF headers."""
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
        headers=CSRF_HEADERS,
    )
