"""Shared test factories and API setup helpers for v2 tests."""
from __future__ import annotations

import secrets
from datetime import date, datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import audit as audit_mod
from app.core import config as config_mod
from app.core import permissions as perm_mod
from app.core import scope as scope_mod
from app.db.codes import CODE_PREFIXES, next_code
from app.models.foundation import Branch, Staff
from app.models.patients import Patient
from app.services import availability as avail_mod
from app.services import calendar_service as cal_mod
from app.services import episode_service as ep_mod
from app.services import followup_service as fu_mod
from app.services import hr_schedule_service as hr_mod
from app.services import patient_service as pt_mod

CSRF_HEADERS: dict[str, str] = {
    "X-Requested-With": "hospai",
    "Origin": "http://testserver",
}


def create_branch(session: Session, name: str = "Test Branch") -> Branch:
    """Insert and flush an active Branch row."""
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
    """Insert and flush an active Staff row."""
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
    """Insert and flush an active Patient row for DB-level tests."""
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


def api_login(client: TestClient, username: str = "admin", password: str = "AdminPass!123"):
    """Sign into a TestClient using valid CSRF headers."""
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
        headers=CSRF_HEADERS,
    )


def freeze_utc(monkeypatch: pytest.MonkeyPatch, target_utc: datetime) -> None:
    """Freeze utc_now() across core and service modules for deterministic tests."""
    fn = lambda: target_utc  # noqa: E731
    for mod in (config_mod, audit_mod, perm_mod, scope_mod, avail_mod, cal_mod, ep_mod, fu_mod, hr_mod, pt_mod):
        if hasattr(mod, "utc_now"):
            monkeypatch.setattr(mod, "utc_now", fn)


def create_staff_with_role(
    client: TestClient,
    *,
    full_name: str,
    username: str,
    role_names: list[str],
    password: str = "Clinician!123",
) -> tuple[dict[str, Any], str]:
    """Create a staff member via API with given roles and activate their password."""
    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200, roles_res.text
    role_map = {r["name"]: r["id"] for r in roles_res.json()}
    res = client.post(
        "/api/staff",
        json={
            "full_name": full_name,
            "username": username,
            "role_ids": [role_map[n] for n in role_names],
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    staff_out = res.json()["staff"]
    temp_pw = res.json()["temporary_password"]

    sub = TestClient(client.app)
    assert api_login(sub, username, temp_pw).status_code == 200
    ch = sub.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": password},
        headers=CSRF_HEADERS,
    )
    assert ch.status_code == 200, ch.text
    return staff_out, password


def set_staff_working_hours(client: TestClient, staff_id: int, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Replace working hours for a staff member via API."""
    res = client.put(f"/api/staff/{staff_id}/working-hours", json={"rows": rows}, headers=CSRF_HEADERS)
    assert res.status_code == 200, res.text
    return res.json()


def create_patient_api(
    client: TestClient,
    *,
    full_name: str = "Lakshmi Iyer",
    phone: str = "9876543210",
    aadhaar: str = "2345 6789 0123",
    date_of_birth: str = "1990-05-14",
    sex: str = "female",
    pincode: str = "560025",
) -> dict[str, Any]:
    """Register an adult patient via POST /api/patients."""
    res = client.post(
        "/api/patients",
        json={
            "full_name": full_name,
            "date_of_birth": date_of_birth,
            "sex": sex,
            "phone": phone,
            "address_line": "14 Residency Road",
            "city": "Bengaluru",
            "pincode": pincode,
            "id_type_value": "Aadhaar",
            "id_number": aadhaar,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    return res.json()


def book_appointment_api(
    client: TestClient,
    *,
    patient_id: int,
    staff_id: int,
    target_date: date,
    start_time: str = "10:00",
    kind: str = "assessment",
    followup_id: int | None = None,
) -> dict[str, Any]:
    """Book an appointment via POST /api/appointments."""
    payload: dict[str, Any] = {
        "patient_id": patient_id,
        "kind": kind,
        "staff_id": staff_id,
        "date": target_date.isoformat(),
        "start_time": start_time,
    }
    if followup_id is not None:
        payload["followup_id"] = followup_id
    res = client.post("/api/appointments", json=payload, headers=CSRF_HEADERS)
    assert res.status_code == 201, res.text
    return res.json()


def create_checked_in_patient_with_episode(
    client: TestClient,
    *,
    doctor_id: int,
    target_date: date,
    start_time: str = "10:00",
    full_name: str = "Checked In Patient",
    phone: str = "9876543210",
    aadhaar: str = "2345 6789 0123",
) -> dict[str, Any]:
    """Register a patient, book an assessment with `doctor_id`, check in, and return patient/appointment/episode."""
    patient = create_patient_api(client, full_name=full_name, phone=phone, aadhaar=aadhaar)
    appointment = book_appointment_api(
        client,
        patient_id=patient["id"],
        staff_id=doctor_id,
        target_date=target_date,
        start_time=start_time,
        kind="assessment",
    )
    ci_res = client.post(f"/api/appointments/{appointment['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci_res.status_code == 200, ci_res.text
    ci_body = ci_res.json()
    return {
        "patient": patient,
        "appointment": ci_body["appointment"],
        "episode": ci_body["episode"],
        "checkin_response": ci_body,
    }
