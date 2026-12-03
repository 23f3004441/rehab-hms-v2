"""Admin staff, last-admin rule, catalogues CRUD, exact money, Alembic guard, and static frontend smoke tests."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.foundation import AuditLog
from app.schemas.admin import rupees_to_paise
from tests.conftest import CSRF_HEADERS, V2_DIR, api_login, make_alembic_config


def test_last_admin_cannot_be_deactivated_or_stripped_and_temp_pw_shown_once(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    staff_list = client.get("/api/staff").json()
    admin_staff = next(s for s in staff_list if s["username"] == "admin")
    roles = client.get("/api/roles").json()
    doctor_role = next(r for r in roles if r["name"] == "Doctor")

    # Cannot deactivate last active Admin
    deact = client.post(
        f"/api/staff/{admin_staff['id']}/deactivate",
        json={"reason": "Testing last admin protection"},
        headers=CSRF_HEADERS,
    )
    assert deact.status_code == 409
    assert deact.json()["error"]["code"] == "LAST_ADMIN"

    # Cannot remove Admin role from last active Admin
    strip_role = client.put(
        f"/api/staff/{admin_staff['id']}/roles",
        json={"role_ids": [doctor_role["id"]]},
        headers=CSRF_HEADERS,
    )
    assert strip_role.status_code == 409
    assert strip_role.json()["error"]["code"] == "LAST_ADMIN"

    # Create another staff -> temporary password shown once, never in GET /api/staff
    created = client.post(
        "/api/staff",
        json={"full_name": "Therapist Two", "username": "ther2", "role_ids": [doctor_role["id"]]},
        headers=CSRF_HEADERS,
    )
    assert created.status_code == 201
    temp_pw = created.json()["temporary_password"]
    assert len(temp_pw) >= 12
    listed = client.get("/api/staff").text
    assert temp_pw not in listed
    assert "temporary_password" not in listed

    # Reset password revokes existing sessions of that staff and issues a new temp password once
    st2_id = created.json()["staff"]["id"]
    reset = client.post(f"/api/staff/{st2_id}/reset-password", headers=CSRF_HEADERS)
    assert reset.status_code == 200
    assert reset.json()["temporary_password"] != temp_pw


def test_catalogues_crud_exact_money_constraints_and_audit(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    assert rupees_to_paise("499.50") == 49950
    with pytest.raises(ValueError):
        rupees_to_paise("12.345")

    # Service: bed_day requires ward_type_value
    bad_bed = client.post(
        "/api/catalogues/services",
        json={"name": "Bed Day", "kind": "bed_day", "pricing": "per_day", "price_rupees": "1500.00"},
        headers=CSRF_HEADERS,
    )
    assert bad_bed.status_code == 422

    # Service: exact money conversion 499.50 -> 49950
    srv = client.post(
        "/api/catalogues/services",
        json={"name": "Initial Assessment", "kind": "consultation", "pricing": "per_visit", "price_rupees": "499.50"},
        headers=CSRF_HEADERS,
    )
    assert srv.status_code == 201
    assert srv.json()["price_paise"] == 49950
    assert srv.json()["price_rupees"] == "499.50"

    # Duplicate active service price returns 409
    dup_srv = client.post(
        "/api/catalogues/services",
        json={"name": "Consultation 2", "kind": "consultation", "pricing": "per_visit", "price_rupees": "600.00"},
        headers=CSRF_HEADERS,
    )
    assert dup_srv.status_code == 409

    # Edit & deactivate service
    srv_id = srv.json()["id"]
    upd = client.put(
        f"/api/catalogues/services/{srv_id}",
        json={"price_rupees": "550.25"},
        headers=CSRF_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["price_paise"] == 55025
    assert client.post(f"/api/catalogues/services/{srv_id}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Packages, Exercises, Inventory, Suppliers, Lab tests + params, Diagnoses, Measures + links, Vital ranges, Ref items
    assert client.post("/api/catalogues/packages", json={"name": "10 Session Pack", "sessions_count": 10, "valid_days": 60, "price_rupees": "6500.00"}, headers=CSRF_HEADERS).status_code == 201
    assert client.post("/api/catalogues/exercises", json={"name": "Quad Sets", "body_region": "Knee"}, headers=CSRF_HEADERS).status_code == 201
    inv = client.post("/api/catalogues/inventory-items", json={"name": "Theraband Red", "kind": "supply", "unit": "strip", "mrp_rupees": "250.00"}, headers=CSRF_HEADERS)
    assert inv.status_code == 201
    assert inv.json()["mrp_paise"] == 25000
    assert client.post("/api/catalogues/suppliers", json={"name": "PhysioSupply India"}, headers=CSRF_HEADERS).status_code == 201

    lab = client.post(
        "/api/catalogues/lab-tests",
        json={
            "name": "Vitamin D",
            "group_name": "Biochemistry",
            "price_rupees": "850.00",
            "parameters": [{"name": "25-OH Vitamin D", "unit": "ng/mL", "ref_low": "30", "ref_high": "100", "sort_order": 1}],
        },
        headers=CSRF_HEADERS,
    )
    assert lab.status_code == 201
    assert len(lab.json()["parameters"]) == 1

    diag = client.post("/api/catalogues/diagnoses", json={"name": "Knee OA", "body_region": "Knee"}, headers=CSRF_HEADERS)
    assert diag.status_code == 201
    meas = client.post(
        "/api/catalogues/outcome-measures",
        json={"code": "koos", "name": "KOOS Pain", "scale_min": "0", "scale_max": "100", "direction": "higher_better", "diagnosis_ids": [diag.json()["id"]]},
        headers=CSRF_HEADERS,
    )
    assert meas.status_code == 201
    assert meas.json()["diagnosis_ids"] == [diag.json()["id"]]

    assert client.post("/api/catalogues/vital-ranges", json={"vital_key": "spo2", "low": "94", "high": "100", "age_min_years": 0, "age_max_years": 150}, headers=CSRF_HEADERS).status_code == 201
    assert client.post("/api/catalogues/ref-items", json={"list_key": "insurance_provider", "value": "Star Health", "label": "Star Health"}, headers=CSRF_HEADERS).status_code == 201
    assert client.get("/api/catalogues/options").status_code == 200

    with Session(bind=engine) as sess:
        upd_audit = sess.scalar(select(AuditLog).where(AuditLog.action == "service_item.update"))
        assert upd_audit is not None
        assert upd_audit.before_json["price_paise"] == 49950
        assert upd_audit.after_json["price_paise"] == 55025


def test_startup_refuses_database_not_at_head(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    behind_db = tmp_path / "behind.db"
    url = f"sqlite:///{behind_db.as_posix()}"
    cfg = make_alembic_config(url)
    command.upgrade(cfg, "0001_foundation")

    app = create_app(url)
    with pytest.raises(RuntimeError, match="Database schema mismatch"):
        with TestClient(app):
            pass


def test_frontend_static_served_and_hygiene_smoke(api_env) -> None:
    client, _engine, _url = api_env
    frontend_dir = V2_DIR / "frontend"
    assert frontend_dir.is_dir()

    r_index = client.get("/")
    r_login = client.get("/login.html")
    r_tokens = client.get("/css/tokens.css")
    r_shell = client.get("/js/shell.js")

    assert r_index.status_code == 200
    assert "/css/tokens.css" in r_index.text
    assert r_login.status_code == 200
    assert r_tokens.status_code == 200
    assert "--primary: #0F6E9E;" in r_tokens.text
    assert r_shell.status_code == 200

    inline_script_re = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
    inline_style_re = re.compile(r"\bstyle\s*=", re.IGNORECASE)
    cdn_re = re.compile(r"https?://", re.IGNORECASE)

    files = [p for p in frontend_dir.rglob("*") if p.is_file() and p.suffix in {".html", ".css", ".js"}]
    assert len(files) >= 14
    for path in files:
        content = path.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Em dash found in {path}"
        assert "&mdash;" not in content, f"HTML em dash found in {path}"
        assert not cdn_re.search(content), f"External URL found in {path}"
        assert not inline_style_re.search(content), f"Inline style found in {path}"
        if path.suffix == ".html":
            assert not inline_script_re.search(content), f"Inline script found in {path}"
