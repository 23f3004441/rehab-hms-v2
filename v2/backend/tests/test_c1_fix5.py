"""Phase C-1 Fix 5 tests: assessing_doctor refusal, scope documentation invariants, and frontend label/regex hygiene."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit as audit_mod
from app.core import config as config_mod
from app.core import permissions as perm_mod
from app.core import scope as scope_mod
from app.db.codes import CODE_PREFIXES, next_code
from app.models.care_plan import Followup
from app.models.clinical import Appointment, Episode, EpisodeClinician
from app.models.enums import EpisodeStatus, FollowupStatus
from app.models.foundation import AuditLog, Branch
from app.services import availability as avail_mod
from app.services import calendar_service as cal_mod
from app.services import episode_service as ep_mod
from app.services import followup_service as fu_mod
from app.services import hr_schedule_service as hr_mod
from app.services import patient_service as pt_mod
from tests.conftest import CSRF_HEADERS, V2_DIR, api_login

IST = ZoneInfo("Asia/Kolkata")
EXPECTED_REFUSAL_MSG = (
    "The assessing doctor records who examined the patient and cannot be reassigned. "
    "Change the responsible doctor instead."
)


def _freeze_utc(monkeypatch: pytest.MonkeyPatch, target_utc: datetime) -> None:
    fn = lambda: target_utc  # noqa: E731
    for mod in (config_mod, audit_mod, perm_mod, scope_mod, avail_mod, cal_mod, ep_mod, fu_mod, hr_mod, pt_mod):
        if hasattr(mod, "utc_now"):
            monkeypatch.setattr(mod, "utc_now", fn)


def _create_staff(client: TestClient, *, full_name: str, username: str, role_names: list[str]) -> tuple[dict, str]:
    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200
    role_map = {r["name"]: r["id"] for r in roles_res.json()}
    res = client.post(
        "/api/staff",
        json={"full_name": full_name, "username": username, "role_ids": [role_map[n] for n in role_names]},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    staff_out = res.json()["staff"]
    temp_pw = res.json()["temporary_password"]
    sub = TestClient(client.app)
    assert api_login(sub, username, temp_pw).status_code == 200
    pw = "Clinician!123"
    assert (
        sub.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": pw},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    return staff_out, pw


def _create_patient(client: TestClient, *, full_name: str, phone: str, aadhaar: str) -> dict:
    res = client.post(
        "/api/patients",
        json={
            "full_name": full_name,
            "date_of_birth": "1990-05-14",
            "sex": "female",
            "phone": phone,
            "address_line": "14 Residency Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560025",
            "id_type_value": "Aadhaar",
            "id_number": aadhaar,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _set_shifts(client: TestClient, staff_id: int, weekdays: list[int]) -> None:
    rows = [
        {"weekday": wd, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}
        for wd in weekdays
    ]
    res = client.put(f"/api/staff/{staff_id}/working-hours", json={"rows": rows}, headers=CSRF_HEADERS)
    assert res.status_code == 200, res.text


def test_c1_fix5_reassign_assessing_doctor_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /api/episodes/{id}/reassign refuses assessing_doctor with 409 REASSIGN_ROLE_NOT_ALLOWED and zero changes."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="DocOne", username="dr_fix5_1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="DocTwo", username="dr_fix5_2", role_names=["Doctor"])
    _set_shifts(client, doc1["id"], [0, 1])
    _set_shifts(client, doc2["id"], [0, 1])
    pt = _create_patient(client, full_name="Meera Patient", phone="9876521001", aadhaar="2345 6789 2001")

    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "09:30"},
        headers=CSRF_HEADERS,
    ).json()
    ep_id = client.post(f"/api/appointments/{bk['id']}/check-in", json={}, headers=CSRF_HEADERS).json()["episode"]["id"]

    with Session(engine) as s:
        audit_before = s.scalar(select(func.count(AuditLog.id)))

    res = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={
            "role": "assessing_doctor",
            "new_staff_id": doc2["id"],
            "reason": "Attempting to reassign assessing doctor role",
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 409, res.text
    err = res.json()["error"]
    assert err["code"] == "REASSIGN_ROLE_NOT_ALLOWED"
    assert err["message"] == EXPECTED_REFUSAL_MSG

    with Session(engine) as s:
        assert s.scalar(select(func.count(AuditLog.id))) == audit_before
        row = s.scalar(
            select(EpisodeClinician).where(
                EpisodeClinician.episode_id == ep_id,
                EpisodeClinician.role == "assessing_doctor",
                EpisodeClinician.to_at.is_(None),
            )
        )
        assert row is not None and row.staff_id == doc1["id"]


def test_c1_fix5_preview_assessing_doctor_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/episodes/{id}/reassign-preview?role=assessing_doctor refuses with 409 REASSIGN_ROLE_NOT_ALLOWED."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="DocOne", username="dr_prev_f5", role_names=["Doctor"])
    pt = _create_patient(client, full_name="Kavya Preview", phone="9876521002", aadhaar="2345 6789 2002")

    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt["id"],
            episode_no=1,
            title="Episode 1",
            status=EpisodeStatus.OPEN.value,
            opened_at=now_utc,
        )
        s.add(ep)
        s.flush()
        s.add(EpisodeClinician(episode_id=ep.id, staff_id=doc1["id"], role="assessing_doctor", from_at=now_utc))
        s.commit()
        ep_id = ep.id

    res = client.get(f"/api/episodes/{ep_id}/reassign-preview?role=assessing_doctor")
    assert res.status_code == 409, res.text
    err = res.json()["error"]
    assert err["code"] == "REASSIGN_ROLE_NOT_ALLOWED"
    assert err["message"] == EXPECTED_REFUSAL_MSG


def test_c1_fix5_scope_after_owner_doctor_reassign_history_preserved(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """After reassigning owner_doctor, assessing_doctor stays active and visible; old owner_doctor keeps scope only if booked/arrived/completed appt remains."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc_assess, pw_assess = _create_staff(client, full_name="Doc Assessing", username="dr_f5_ass", role_names=["Doctor"])
    doc_own_old, pw_own_old = _create_staff(client, full_name="Doc Owner Old", username="dr_f5_oo", role_names=["Doctor"])
    doc_own_new, pw_own_new = _create_staff(client, full_name="Doc Owner New", username="dr_f5_on", role_names=["Doctor"])
    for d in (doc_assess, doc_own_old, doc_own_new):
        _set_shifts(client, d["id"], [0, 1])

    # Patient A: doc_assess is assessing_doctor, doc_own_old is owner_doctor with NO appointments -> doc_own_old loses scope after reassign
    pt_a = _create_patient(client, full_name="Scope A", phone="9876521003", aadhaar="2345 6789 2003")
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        ep_a = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt_a["id"],
            episode_no=1,
            title="Ep A",
            status=EpisodeStatus.OPEN.value,
            opened_at=now_utc,
        )
        s.add(ep_a)
        s.flush()
        s.add_all([
            EpisodeClinician(episode_id=ep_a.id, staff_id=doc_assess["id"], role="assessing_doctor", from_at=now_utc),
            EpisodeClinician(episode_id=ep_a.id, staff_id=doc_own_old["id"], role="owner_doctor", from_at=now_utc),
        ])
        s.commit()
        ep_a_id = ep_a.id

    ra_a = client.post(
        f"/api/episodes/{ep_a_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc_own_new["id"], "reason": "Transferring care to new responsible doctor"},
        headers=CSRF_HEADERS,
    )
    assert ra_a.status_code == 200

    c_assess = TestClient(client.app)
    c_old = TestClient(client.app)
    c_new = TestClient(client.app)
    assert api_login(c_assess, "dr_f5_ass", pw_assess).status_code == 200
    assert api_login(c_old, "dr_f5_oo", pw_own_old).status_code == 200
    assert api_login(c_new, "dr_f5_on", pw_own_new).status_code == 200

    assert c_assess.get("/api/patients").json()["total"] == 1
    assert c_old.get("/api/patients").json()["total"] == 0
    assert c_new.get("/api/patients").json()["total"] == 1

    # assessing_doctor row retains history (to_at is None, from_at preserved)
    with Session(engine) as s:
        assess_row = s.scalar(
            select(EpisodeClinician).where(
                EpisodeClinician.episode_id == ep_a_id,
                EpisodeClinician.role == "assessing_doctor",
            )
        )
        assert assess_row is not None and assess_row.to_at is None and assess_row.staff_id == doc_assess["id"]

    # Patient B: doc_own_old has a KEPT booked follow_up appointment -> doc_own_old keeps scope for Patient B
    pt_b = _create_patient(client, full_name="Scope B", phone="9876521004", aadhaar="2345 6789 2004")
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        ep_b = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt_b["id"],
            episode_no=1,
            title="Ep B",
            status=EpisodeStatus.OPEN.value,
            opened_at=now_utc,
        )
        s.add(ep_b)
        s.flush()
        s.add(EpisodeClinician(episode_id=ep_b.id, staff_id=doc_own_old["id"], role="owner_doctor", from_at=now_utc))
        fu_b = Followup(episode_id=ep_b.id, check_label="Review", due_on=tue, status=FollowupStatus.DUE.value)
        s.add(fu_b)
        s.commit()
        ep_b_id, fu_b_id = ep_b.id, fu_b.id

    a_b = client.post(
        "/api/appointments",
        json={"patient_id": pt_b["id"], "kind": "follow_up", "staff_id": doc_own_old["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu_b_id},
        headers=CSRF_HEADERS,
    ).json()
    ra_b = client.post(
        f"/api/episodes/{ep_b_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc_own_new["id"],
            "reason": "Transferring care while keeping booked review",
            "move_future_appointments": False,
            "appointments": [{"appointment_id": a_b["id"], "action": "keep"}],
        },
        headers=CSRF_HEADERS,
    )
    assert ra_b.status_code == 200
    assert c_old.get("/api/patients").json()["total"] == 1


def test_c1_fix5_static_no_raw_role_keys_or_regex_outside_validate() -> None:
    """Verify patient_record.js uses shared role label map from ui.js with zero regex literals and zero em dashes."""
    pr_js = (V2_DIR / "frontend" / "js" / "screens" / "patient_record.js").read_text(encoding="utf-8")
    ui_js = (V2_DIR / "frontend" / "js" / "ui.js").read_text(encoding="utf-8")
    assert "EPISODE_ROLE_LABELS" in ui_js and "formatEpisodeRoleLabel" in ui_js
    assert "formatEpisodeRoleLabel" in pr_js
    assert "/_/g" not in pr_js
    assert ".replace(" not in pr_js

    for rel in (
        "frontend/js/ui.js",
        "frontend/js/screens/patient_record.js",
        "backend/app/services/episode_service.py",
        "backend/app/routers/calendar.py",
        "docs/ASSUMPTIONS.md",
        "docs/API_FOUNDATION.md",
        "docs/C1_FIX4_TEST_MAP.md",
        "docs/C1_FIX5_TEST_MAP.md",
        "scripts/smoke_frontend_c1_fix5.mjs",
        "backend/tests/test_c1_fix5.py",
        "backend/tests/test_c1_fix5_frontend.py",
    ):
        p = V2_DIR / rel
        if p.exists():
            assert "\u2014" not in p.read_text(encoding="utf-8"), f"Em dash found in {rel}"
