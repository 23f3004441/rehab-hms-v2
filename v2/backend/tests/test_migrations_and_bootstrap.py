"""Tests for Alembic upgrade/downgrade/upgrade, zero schema drift, bootstrap idempotency, and create_admin."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from app.core.settings_registry import SETTINGS_REGISTRY, validate_setting_value
from app.db.session import create_db_engine
from app.models.billing import Invoice
from app.models.catalogues import Exercise, LabTest, Package, ServiceItem
from app.models.clinical import Appointment
from app.models.foundation import Branch, Permission, RefItem, Role, RolePermission, Setting, StaffRole, UserAccount
from app.models.patients import Patient
from bootstrap import PERMISSION_CATALOGUE, run_bootstrap
from create_admin import create_admin_user
from tests.conftest import make_alembic_config


def test_alembic_check_zero_drift(db_url: str, db_engine) -> None:
    """Running alembic check against the migrated database must detect zero schema differences."""
    _ = db_engine
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = db_url
    try:
        cfg = make_alembic_config(db_url)
        command.check(cfg)
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


def test_alembic_upgrade_downgrade_upgrade_cycle(tmp_path: Path) -> None:
    """Full linear chain upgrades to head, downgrades cleanly to base, and re-upgrades to head."""
    cycle_db = tmp_path / "cycle.db"
    url = f"sqlite:///{cycle_db.as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0011_patient_dob_approx_guardian_active")
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        command.check(cfg)

        engine = create_db_engine(url)
        try:
            insp = inspect(engine)
            tables = set(insp.get_table_names()) - {"alembic_version"}
            views = set(insp.get_view_names())
            assert len(tables) == 123
            assert len(views) == 10
            patient_cols = {c["name"] for c in insp.get_columns("patient")}
            guardian_cols = {c["name"] for c in insp.get_columns("patient_guardian")}
            wh_cols = {c["name"] for c in insp.get_columns("working_hours")}
            assert "dob_is_approximate" in patient_cols
            assert {"is_active", "deactivated_at", "deactivated_by_staff_id"}.issubset(guardian_cols)
            assert {"break_start", "break_end"}.issubset(wh_cols)
        finally:
            engine.dispose()
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


def test_bootstrap_idempotent_and_no_dummy_data(db_session: Session) -> None:
    """Bootstrap populates defaults cleanly, creates zero dummy/price data, and repeats with no change."""
    run_bootstrap(db_session)

    counts_after_first = {
        "branches": db_session.scalar(select(func.count()).select_from(Branch)),
        "settings": db_session.scalar(select(func.count()).select_from(Setting)),
        "permissions": db_session.scalar(select(func.count()).select_from(Permission)),
        "roles": db_session.scalar(select(func.count()).select_from(Role)),
        "role_permissions": db_session.scalar(select(func.count()).select_from(RolePermission)),
        "ref_items": db_session.scalar(select(func.count()).select_from(RefItem)),
    }

    assert counts_after_first["branches"] == 1
    assert counts_after_first["settings"] == len(SETTINGS_REGISTRY) == 23
    assert counts_after_first["permissions"] == len(PERMISSION_CATALOGUE) == 35
    assert counts_after_first["roles"] == 13
    assert counts_after_first["ref_items"] == 58  # 3+6+4+3+3+11+0 + service_category 8, discount_reason 6, complaint_category 7, discontinuation_reason 7

    # Non-Admin roles never receive approval or scope permissions
    non_admin_special = db_session.execute(
        text(
            """
            SELECT r.name, p.key
            FROM role_permission rp
            JOIN role r ON r.id = rp.role_id
            JOIN permission p ON p.id = rp.permission_id
            WHERE r.name NOT IN ('Admin', 'Finance Manager') AND p.kind IN ('approval', 'scope')
            """
        )
    ).all()
    assert non_admin_special == []

    # No dummy/seed operational or catalogue prices exist
    for model in (Patient, Appointment, Invoice, ServiceItem, Package, Exercise, LabTest):
        assert db_session.scalar(select(func.count()).select_from(model)) == 0

    # Run bootstrap a second time inside the same transaction
    run_bootstrap(db_session)

    counts_after_second = {
        "branches": db_session.scalar(select(func.count()).select_from(Branch)),
        "settings": db_session.scalar(select(func.count()).select_from(Setting)),
        "permissions": db_session.scalar(select(func.count()).select_from(Permission)),
        "roles": db_session.scalar(select(func.count()).select_from(Role)),
        "role_permissions": db_session.scalar(select(func.count()).select_from(RolePermission)),
        "ref_items": db_session.scalar(select(func.count()).select_from(RefItem)),
    }
    assert counts_after_second == counts_after_first


def test_create_admin_script_helper(db_session: Session) -> None:
    """create_admin_user creates staff, Argon2-hashed user account, and Admin role assignment."""
    run_bootstrap(db_session)
    staff, account = create_admin_user(
        db_session,
        username="SuperAdmin",
        password="StrongPassword!123",
        full_name="Clinic Administrator",
        email="admin@clinic.local",
    )

    assert staff.code.startswith("STF-")
    assert account.username == "SuperAdmin"
    assert account.password_hash.startswith("$argon2")
    admin_role = db_session.scalar(select(Role).where(Role.name == "Admin"))
    assert admin_role is not None
    assigned = db_session.scalar(
        select(StaffRole).where(StaffRole.staff_id == staff.id, StaffRole.role_id == admin_role.id)
    )
    assert assigned is not None
    assert db_session.scalar(select(func.count()).select_from(UserAccount)) == 1


def test_settings_registry_validation() -> None:
    """settings_registry validates known keys and rejects unknown or out-of-range values."""
    assert validate_setting_value("episode_window_days", 0) == 0
    assert validate_setting_value("refund_policy", {"mode": "partial", "partial_percent": 80}) == {
        "mode": "partial",
        "partial_percent": 80,
    }
    assert validate_setting_value("followup_weeks", [2, 6]) == [2, 6]
    with pytest.raises(ValueError):
        validate_setting_value("unknown_key", 1)
    with pytest.raises(ValueError):
        validate_setting_value("slot_minutes_assessment", 0)
