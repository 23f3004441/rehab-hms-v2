"""Phase C-1 Fix tests: bookable clinicians, time & pay copy/chips/leave, centre hours, strict fixed-length inputs."""
from __future__ import annotations

import json
import subprocess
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
from app.models.clinical import Appointment, Episode
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    EpisodeStatus,
    FollowupStatus,
)
from app.models.foundation import AuditLog, Branch
from app.models.staff_ops import WorkingHours
from app.services import availability as avail_mod
from app.services import calendar_service as cal_mod
from app.services import episode_service as ep_mod
from app.services import followup_service as fu_mod
from app.services import hr_schedule_service as hr_mod
from app.services import patient_service as pt_mod
from tests.conftest import CSRF_HEADERS, V2_DIR, api_login

IST = ZoneInfo("Asia/Kolkata")


def _freeze_utc(monkeypatch: pytest.MonkeyPatch, target_utc: datetime) -> None:
    fn = lambda: target_utc  # noqa: E731
    for mod in (config_mod, audit_mod, perm_mod, scope_mod, avail_mod, cal_mod, ep_mod, fu_mod, hr_mod, pt_mod):
        if hasattr(mod, "utc_now"):
            monkeypatch.setattr(mod, "utc_now", fn)


def _create_staff(
    client: TestClient,
    *,
    full_name: str,
    username: str,
    role_names: list[str],
    password: str = "Clinician!123",
) -> tuple[dict, str]:
    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200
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
    assert (
        sub.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": password},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    return staff_out, password


def _create_patient(
    client: TestClient,
    *,
    full_name: str = "Lakshmi Iyer",
    phone: str = "9876543210",
    aadhaar: str = "234567890123",
) -> dict:
    res = client.post(
        "/api/patients",
        json={
            "full_name": full_name,
            "date_of_birth": "1990-05-14",
            "sex": "female",
            "phone": phone,
            "address_line": "14 Residency Road",
            "city": "Bengaluru",
            "pincode": "560025",
            "id_type_value": "Aadhaar",
            "id_number": aadhaar,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _set_working_hours(client: TestClient, staff_id: int, rows: list[dict]) -> dict:
    res = client.put(f"/api/staff/{staff_id}/working-hours", json={"rows": rows}, headers=CSRF_HEADERS)
    assert res.status_code == 200, res.text
    return res.json()


def test_c1_fix_bookable_clinicians_and_doctor_detection(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    admin_only, _ = _create_staff(client, full_name="Admin Only", username="adm_only", role_names=["Admin"])
    doc_only, _ = _create_staff(client, full_name="Dr. Pure", username="dr_pure", role_names=["Doctor"])
    adm_doc, _ = _create_staff(client, full_name="Dr. Admin", username="dr_adm", role_names=["Admin", "Doctor"])
    ther_only, _ = _create_staff(client, full_name="Ther. Pure", username="th_pure", role_names=["Therapist"])
    nurse_only, _ = _create_staff(client, full_name="Nurse Pure", username="nu_pure", role_names=["Nurse"])

    # Custom Doctor role (non-system, clinical edit perms) should also qualify
    c_role = client.post("/api/roles", json={"name": "Consultant Physiatrist"}, headers=CSRF_HEADERS).json()
    assert (
        client.put(
            f"/api/roles/{c_role['id']}/permissions",
            json={
                "grants": [
                    {"permission_key": "assessment", "level": "edit"},
                    {"permission_key": "careplan.clinical", "level": "edit"},
                    {"permission_key": "progress_discharge", "level": "edit"},
                ]
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    roles_all = client.get("/api/roles").json()
    assert c_role["id"] in {r["id"] for r in roles_all}
    custom_doc, _ = _create_staff(client, full_name="Dr. Custom", username="dr_cust", role_names=["Consultant Physiatrist"])

    # Give everyone Monday working hours so non-doctor refusals are strictly for role, not missing hours
    for st in (admin_only, doc_only, adm_doc, ther_only, nurse_only, custom_doc):
        _set_working_hours(
            client,
            st["id"],
            [
                {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
                {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            ],
        )

    # Check bookable-staff endpoint for assessment, reconsultation, follow_up
    expected_doc_ids = {doc_only["id"], adm_doc["id"], custom_doc["id"]}
    for kind in ("assessment", "reconsultation", "follow_up"):
        got_ids = {s["id"] for s in client.get(f"/api/calendar/bookable-staff?kind={kind}").json()}
        assert got_ids == expected_doc_ids
        assert admin_only["id"] not in got_ids
        assert ther_only["id"] not in got_ids
        assert nurse_only["id"] not in got_ids

    # Calendar Week staff filter and next-available use the exact same rule
    week_staff_ids = {s["id"] for s in client.get(f"/api/calendar/week?start={mon.isoformat()}").json()["staff"]}
    assert week_staff_ids == expected_doc_ids
    assert client.get(f"/api/calendar/next-available?staff_id={admin_only['id']}&kind=assessment&from_date={mon.isoformat()}").json() is None
    assert client.get(f"/api/calendar/next-available?staff_id={ther_only['id']}&kind=assessment&from_date={mon.isoformat()}").json() is None
    adm_doc_nxt = client.get(f"/api/calendar/next-available?staff_id={adm_doc['id']}&kind=assessment&from_date={mon.isoformat()}").json()
    assert adm_doc_nxt is not None and adm_doc_nxt["date"] == mon.isoformat()

    # Seed patient with closed episode + due follow-up to test all three kinds (create and reschedule)
    pt = _create_patient(client)
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(
            code=next_code(session, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt["id"],
            episode_no=1,
            title="Initial Episode",
            status=EpisodeStatus.CLOSED.value,
            opened_at=datetime.combine(mon - timedelta(days=20), time(9, 0), tzinfo=IST).astimezone(timezone.utc),
            closed_at=datetime.combine(mon - timedelta(days=5), time(12, 0), tzinfo=IST).astimezone(timezone.utc),
        )
        session.add(ep)
        session.flush()
        fu = Followup(episode_id=ep.id, check_label="2-week check", due_on=mon, status=FollowupStatus.DUE.value)
        session.add(fu)
        session.commit()
        fu_id = fu.id

    # Admin-only and Therapist-only refused with 422 VALIDATION_ERROR on staff_id for all 3 kinds on create
    for bad_staff in (admin_only["id"], ther_only["id"]):
        for kind, extra in [("assessment", {}), ("reconsultation", {}), ("follow_up", {"followup_id": fu_id})]:
            resp = client.post(
                "/api/appointments",
                json={"patient_id": pt["id"], "kind": kind, "staff_id": bad_staff, "date": mon.isoformat(), "start_time": "10:00", **extra},
                headers=CSRF_HEADERS,
            )
            assert resp.status_code == 422, f"{kind} / {bad_staff}: {resp.text}"
            err = resp.json()["error"]
            assert err["code"] == "VALIDATION_ERROR"
            assert "This person cannot be booked for this kind of appointment" in err["fields"]["staff_id"]

    # Booking + rescheduling across all 3 kinds works with Doctor and Admin+Doctor, refuses non-doctor on reschedule
    for kind, time_slot, extra in [
        ("assessment", "10:00", {}),
        ("reconsultation", "12:00", {}),
        ("follow_up", "14:00", {"followup_id": fu_id}),
    ]:
        bk = client.post(
            "/api/appointments",
            json={"patient_id": pt["id"], "kind": kind, "staff_id": adm_doc["id"], "date": mon.isoformat(), "start_time": time_slot, **extra},
            headers=CSRF_HEADERS,
        )
        assert bk.status_code == 201, bk.text
        appt_id = bk.json()["id"]

        for bad_staff in (admin_only["id"], ther_only["id"]):
            rs_bad = client.post(
                f"/api/appointments/{appt_id}/reschedule",
                json={
                    "staff_id": bad_staff,
                    "date": (mon + timedelta(days=1)).isoformat(),
                    "start_time": time_slot,
                    "reason": "Attempting reschedule to non doctor staff",
                },
                headers=CSRF_HEADERS,
            )
            assert rs_bad.status_code == 422
            assert rs_bad.json()["error"]["code"] == "VALIDATION_ERROR"
            assert "This person cannot be booked for this kind of appointment" in rs_bad.json()["error"]["fields"]["staff_id"]

        rs_ok = client.post(
            f"/api/appointments/{appt_id}/reschedule",
            json={
                "staff_id": doc_only["id"],
                "date": (mon + timedelta(days=1)).isoformat(),
                "start_time": time_slot,
                "reason": "Handing appointment over to Dr Pure",
            },
            headers=CSRF_HEADERS,
        )
        assert rs_ok.status_code == 200
        # Cancel to keep active assessment/reconsultation count clear for the next kind in loop
        assert (
            client.post(
                f"/api/appointments/{appt_id}/cancel",
                json={"reason": "Resetting slot for next test case"},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )


def test_c1_fix_copy_working_hours_and_weekday_expansion(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc_src, _ = _create_staff(client, full_name="Dr. Source", username="dr_src", role_names=["Doctor"])
    doc_t1, _ = _create_staff(client, full_name="Dr. Target One", username="dr_t1", role_names=["Doctor"])
    ther_t2, _ = _create_staff(client, full_name="Ther. Target Two", username="th_t2", role_names=["Therapist"])
    adm_only, _ = _create_staff(client, full_name="Admin Target", username="adm_t", role_names=["Admin"])
    rec_only, pw_rec = _create_staff(client, full_name="Recep Target", username="rec_t", role_names=["Reception"])

    # Weekday chip expansion on Mon..Fri stores 5 separate rows
    expanded = [
        {"weekday": wd, "start_time": "09:00", "end_time": "17:00", "shift_label": "Day", "valid_from": "2026-01-01"}
        for wd in range(5)
    ]
    res_put = _set_working_hours(client, doc_src["id"], expanded)
    assert len(res_put["rows"]) == 5
    with Session(engine) as session:
        stored_days = sorted(
            session.scalars(select(WorkingHours.weekday).where(WorkingHours.staff_id == doc_src["id"])).all()
        )
        assert stored_days == [0, 1, 2, 3, 4]

    # Seed an existing shift + future booked appointment on doc_t1 (Tue 15:00) to verify replace warnings
    _set_working_hours(
        client,
        doc_t1["id"],
        [{"weekday": 1, "start_time": "09:00", "end_time": "18:00", "valid_from": "2026-01-01"}],
    )
    pt = _create_patient(client)
    tue = mon + timedelta(days=1)
    assert (
        client.post(
            "/api/appointments",
            json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc_t1["id"], "date": tue.isoformat(), "start_time": "17:00"},
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )

    # Non-admin denied
    c_rec = TestClient(client.app)
    assert api_login(c_rec, "rec_t", pw_rec).status_code == 200
    assert (
        c_rec.post(
            "/api/hr/working-hours/copy",
            json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_t1["id"]], "mode": "replace"},
            headers=CSRF_HEADERS,
        ).status_code
        == 403
    )

    # Non-schedulable targets (Admin-only, Reception) refused atomically with zero audit writes
    with Session(engine) as session:
        audit_before = int(session.scalar(select(func.count(AuditLog.id))) or 0)
    for bad_t in (adm_only["id"], rec_only["id"]):
        r_bad = client.post(
            "/api/hr/working-hours/copy",
            json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_t1["id"], bad_t], "mode": "replace"},
            headers=CSRF_HEADERS,
        )
        assert r_bad.status_code == 422 and r_bad.json()["error"]["code"] == "VALIDATION_ERROR"

    # Max 50 targets enforced; self-copy rejected
    over50 = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": list(range(100, 151)), "mode": "replace"},
        headers=CSRF_HEADERS,
    )
    assert over50.status_code == 422
    self_cp = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_src["id"]], "mode": "replace"},
        headers=CSRF_HEADERS,
    )
    assert self_cp.status_code == 422
    with Session(engine) as session:
        assert int(session.scalar(select(func.count(AuditLog.id))) or 0) == audit_before

    # Replace mode succeeds across Doctor + Therapist, writes 1 audit row per target, surfaces clash on doc_t1
    cp_rep = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_t1["id"], ther_t2["id"]], "mode": "replace"},
        headers=CSRF_HEADERS,
    )
    assert cp_rep.status_code == 200, cp_rep.text
    rep_data = cp_rep.json()
    assert len(rep_data["targets"]) == 2
    t1_res = next(t for t in rep_data["targets"] if t["staff_id"] == doc_t1["id"])
    assert t1_res["copied_count"] == 5 and len(t1_res["warnings"]) == 1  # Tue 17:00 outside new 09:00-17:00

    with Session(engine) as session:
        cp_audits = session.scalars(
            select(AuditLog).where(AuditLog.action == "working_hours.copy")
        ).all()
        assert {a.entity_id for a in cp_audits} == {doc_t1["id"], ther_t2["id"]}
        assert len(cp_audits) == 2

    # Add mode overlap refused atomically (doc_t1 already has Mon-Fri 09:00-17:00, ther_t2 only Sat)
    _set_working_hours(
        client,
        ther_t2["id"],
        [{"weekday": 5, "start_time": "09:00", "end_time": "13:00", "valid_from": "2026-01-01"}],
    )
    ov_add = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [ther_t2["id"], doc_t1["id"]], "mode": "add"},
        headers=CSRF_HEADERS,
    )
    assert ov_add.status_code == 422 and ov_add.json()["error"]["code"] == "VALIDATION_ERROR"
    # Verify rollback: ther_t2 still has only 1 row (Sat), not 1+5!
    assert len(client.get(f"/api/staff/{ther_t2['id']}/working-hours").json()) == 1

    # Add mode without overlap succeeds and appends Mon-Fri alongside ther_t2's Sat shift
    ok_add = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [ther_t2["id"]], "mode": "add"},
        headers=CSRF_HEADERS,
    )
    assert ok_add.status_code == 200
    assert len(client.get(f"/api/staff/{ther_t2['id']}/working-hours").json()) == 6


def test_c1_fix_leave_filtering_and_centre_hours_validation(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    d1, _ = _create_staff(client, full_name="Yumna Ali", username="dr_yumna", role_names=["Doctor"])
    d2, _ = _create_staff(client, full_name="Rohan Rao", username="dr_rohan", role_names=["Doctor"])

    assert (
        client.post(
            "/api/leave",
            json={"staff_id": d1["id"], "leave_type_value": "Casual", "from_date": "2026-07-01", "to_date": "2026-07-02", "reason": "Family function out of station"},
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/leave",
            json={"staff_id": d2["id"], "leave_type_value": "Sick", "from_date": "2026-07-03", "to_date": "2026-07-03", "reason": "Medical checkup appointment today"},
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )

    # Scoped to selected staff vs everyone
    yumna_only = client.get(f"/api/leave?staff_id={d1['id']}").json()
    everyone = client.get("/api/leave").json()
    assert len(yumna_only) == 1 and yumna_only[0]["staff_id"] == d1["id"]
    assert {r["staff_id"] for r in everyone} == {d1["id"], d2["id"]}

    # Centre hours validation: valid closed day allowed; bad format/range/order/one-sided rejected 422 per field
    base_hours = client.get("/api/settings").json()
    ch = next(s["value"] for s in base_hours if s["key"] == "centre_hours")

    closed_ok = {**ch, "saturday": {"open": None, "close": None}}
    assert client.put("/api/settings/centre_hours", json={"value": closed_ok}, headers=CSRF_HEADERS).status_code == 200

    bad_cases = [
        ({**ch, "monday": {"open": "9:00", "close": "17:00"}}, "value.monday.open"),
        ({**ch, "monday": {"open": "25:00", "close": "17:00"}}, "value.monday.open"),
        ({**ch, "monday": {"open": "09:00", "close": "10:60"}}, "value.monday.close"),
        ({**ch, "tuesday": {"open": "17:00", "close": "09:00"}}, "value.tuesday.close"),
        ({**ch, "tuesday": {"open": "09:00", "close": "09:00"}}, "value.tuesday.close"),
        ({**ch, "wednesday": {"open": "09:00", "close": None}}, "value.wednesday.close"),
        ({**ch, "wednesday": {"open": None, "close": "17:00"}}, "value.wednesday.close"),
    ]
    for bad_val, expected_field in bad_cases:
        res = client.put("/api/settings/centre_hours", json={"value": bad_val}, headers=CSRF_HEADERS)
        assert res.status_code == 422, f"{expected_field}: {res.text}"
        err = res.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert expected_field in err["fields"]


def test_c1_fix_strict_fixed_length_server_and_catalogue(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    rules = client.get("/api/validation-rules").json()["rules"]
    assert rules["phone_person"]["min_length"] == 10 and rules["phone_person"]["max_length"] == 10
    assert rules["phone_org"]["min_length"] == 8 and rules["phone_org"]["max_length"] == 12
    assert rules["aadhaar"]["min_length"] == 12 and rules["aadhaar"]["max_length"] == 12
    assert rules["pincode"]["min_length"] == 6 and rules["pincode"]["max_length"] == 6
    assert rules["age_years"]["max_length"] == 3
    assert rules["sessions_count"]["max_length"] == 3
    assert rules["valid_days"]["max_length"] == 4
    assert rules["reorder_level"]["max_length"] == 7
    assert rules["money"]["max_length"] == 10
    assert rules["time_hhmm"]["max_length"] == 5

    # Seed valid records for nested guardian/enquiry/staff/supplier checks
    minor = client.post(
        "/api/patients",
        json={
            "full_name": "Kiran Child",
            "date_of_birth": "2018-01-01",
            "sex": "male",
            "phone": "9876543210",
            "address_line": "10 MG Road",
            "city": "Bengaluru",
            "no_id_basis": "child_with_guardian",
            "guardians": [{"name": "Parent Rao", "phone": "9876500001", "relationship_value": "Mother", "is_primary": True}],
        },
        headers=CSRF_HEADERS,
    )
    assert minor.status_code == 201
    minor_id = minor.json()["id"]
    enq_id = client.post("/api/enquiries", json={"name": "Enq Lead", "phone": "9876500002"}, headers=CSRF_HEADERS).json()["id"]
    stf_id = _create_staff(client, full_name="Staff Check", username="stf_chk", role_names=["Reception"])[0]["id"]
    sup_id = client.post("/api/catalogues/suppliers", json={"name": "Med Corp", "phone": "08023456789"}, headers=CSRF_HEADERS).json()["id"]

    with Session(engine) as session:
        audit_before = int(session.scalar(select(func.count(AuditLog.id))) or 0)

    def _adult(**kw):
        d = {
            "full_name": "Adult Test",
            "date_of_birth": "1990-01-01",
            "sex": "female",
            "phone": "9876512345",
            "address_line": "22 Park St",
            "city": "Bengaluru",
            "pincode": "560001",
            "id_type_value": "Aadhaar",
            "id_number": "234567890987",
        }
        d.update(kw)
        return d

    bad_cases = [
        # Patient phone over-length / wrong first digit
        ("POST", "/api/patients", _adult(phone="98765432101"), "phone"),
        ("POST", "/api/patients", _adult(phone="5876543210"), "phone"),
        # Guardian phone over-length / wrong first digit (create and nested add)
        (
            "POST",
            "/api/patients",
            {
                "full_name": "Mini Two",
                "date_of_birth": "2019-01-01",
                "sex": "male",
                "phone": "9876500099",
                "address_line": "10 MG Road",
                "city": "Bengaluru",
                "no_id_basis": "child_with_guardian",
                "guardians": [{"name": "Mom Two", "phone": "98765432101", "relationship_value": "Mother", "is_primary": True}],
            },
            "phone",
        ),
        ("POST", f"/api/patients/{minor_id}/guardians", {"name": "Dad Rao", "phone": "4876543210", "relationship_value": "Father"}, "phone"),
        ("POST", f"/api/patients/{minor_id}/guardians", {"name": "Dad Rao", "phone": "98765432101", "relationship_value": "Father"}, "phone"),
        # Enquiry phone
        ("POST", "/api/enquiries", {"name": "Bad Enq", "phone": "98765432101"}, "phone"),
        ("PUT", f"/api/enquiries/{enq_id}", {"phone": "3876543210"}, "phone"),
        # Staff phone
        ("POST", "/api/staff", {"full_name": "Bad Staff", "username": "bad_stf_ph", "phone": "98765432101"}, "phone"),
        ("PATCH", f"/api/staff/{stf_id}", {"phone": "1876543210"}, "phone"),
        # Supplier / organisation phone (over 12 digits, under 8 digits, all identical)
        ("POST", "/api/catalogues/suppliers", {"name": "Bad Sup", "phone": "1234567890123"}, "phone"),
        ("PUT", f"/api/catalogues/suppliers/{sup_id}", {"phone": "1234567"}, "phone"),
        ("PUT", f"/api/catalogues/suppliers/{sup_id}", {"phone": "0000000000"}, "phone"),
        # Aadhaar over-length (13 digits) / wrong first digit (0/1)
        ("POST", "/api/patients", _adult(id_number="2345678901234"), "id_number"),
        ("POST", "/api/patients", _adult(id_number="134567890123"), "id_number"),
        # Pincode over-length (7 digits) / wrong first digit (0)
        ("POST", "/api/patients", _adult(pincode="5600012"), "pincode"),
        ("POST", "/api/patients", _adult(pincode="060001"), "pincode"),
    ]
    for method, path, payload, field_name in bad_cases:
        resp = client.request(method, path, json=payload, headers=CSRF_HEADERS)
        assert resp.status_code == 422, f"{method} {path} {payload}: {resp.text}"
        err = resp.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert any(field_name in k for k in err["fields"]), f"Expected {field_name} in {err['fields']}"

    with Session(engine) as session:
        assert int(session.scalar(select(func.count(AuditLog.id))) or 0) == audit_before


def test_c1_fix_frontend_validate_js_live_and_static_checks(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    cat_json = client.get("/api/validation-rules").json()
    validate_js_url = (V2_DIR / "frontend" / "js" / "validate.js").resolve().as_uri()

    node_script = """
import { setValidationCatalogue, applyRuleAttributes, validateControl } from """ + json.dumps(validate_js_url) + """;
import assert from "node:assert/strict";

const catalogue = """ + json.dumps(cat_json) + """;
setValidationCatalogue(catalogue);

function makeControl() {
  const listeners = {};
  const attrs = {};
  const classes = new Set();
  const errNode = { textContent: "", classList: { add() {}, remove() {}, contains() { return true; } } };
  return {
    tagName: "INPUT",
    type: "text",
    value: "",
    required: false,
    disabled: false,
    maxLength: -1,
    inputMode: "",
    selectionStart: 0,
    selectionEnd: 0,
    dataset: {},
    classList: { add(c) { classes.add(c); }, remove(c) { classes.delete(c); }, contains(c) { return classes.has(c); } },
    setAttribute(k, v) { attrs[k] = String(v); },
    removeAttribute(k) { delete attrs[k]; },
    closest() { return null; },
    nextElementSibling: errNode,
    addEventListener(ev, fn) { listeners[ev] = listeners[ev] || []; listeners[ev].push(fn); },
    setRangeText(txt) { this.value = txt; },
    emit(ev, extra = {}) {
      let prevented = false;
      for (const fn of (listeners[ev] || [])) {
        fn({ preventDefault() { prevented = true; }, ...extra });
      }
      return prevented;
    },
  };
}

// 1. Phone person: maxlength 10, digits-only typing, India prefix paste stripping
const ph = makeControl();
applyRuleAttributes(ph, "phone_person", { required: true });
assert.equal(ph.maxLength, 10);
assert.equal(ph.inputMode, "numeric");
ph.value = "98-ab 76543210";
ph.emit("input");
assert.equal(ph.value, "9876543210");
ph.emit("paste", { clipboardData: { getData: () => "+91 98765 43210" } });
assert.equal(ph.value, "9876543210");
assert.equal(validateControl(ph), true);
ph.emit("paste", { clipboardData: { getData: () => "09876543210" } });
assert.equal(ph.value, "9876543210");
ph.emit("paste", { clipboardData: { getData: () => "919876543210" } });
assert.equal(ph.value, "9876543210");
ph.value = "5876543210";
assert.equal(validateControl(ph), false);

// 2. Organisation phone: maxlength 12
const org = makeControl();
applyRuleAttributes(org, "phone_org", { required: false });
assert.equal(org.maxLength, 12);

// 3. Aadhaar: maxlength 12, digits only, first digit 2-9
const aad = makeControl();
applyRuleAttributes(aad, "aadhaar", { required: true });
assert.equal(aad.maxLength, 12);
aad.value = "2345 6789-012345";
aad.emit("input");
assert.equal(aad.value, "234567890123");
assert.equal(validateControl(aad), true);
aad.value = "134567890123";
assert.equal(validateControl(aad), false);

// 4. Pincode: maxlength 6, digits only, first digit 1-9
const pin = makeControl();
applyRuleAttributes(pin, "pincode", { required: true });
assert.equal(pin.maxLength, 6);
pin.value = "5600019";
pin.emit("input");
assert.equal(pin.value, "560001");
assert.equal(validateControl(pin), true);

// 5. Age: maxlength 3, digits only
const age = makeControl();
applyRuleAttributes(age, "age_years", { required: false });
assert.equal(age.maxLength, 3);
age.value = "25a99";
age.emit("input");
assert.equal(age.value, "259");
assert.equal(validateControl(age), false);

// 6. Time HH:MM: maxlength 5, digits and single colon only
const tm = makeControl();
applyRuleAttributes(tm, "time_hhmm", { required: true });
assert.equal(tm.maxLength, 5);
tm.value = "09:30abc";
tm.emit("input");
assert.equal(tm.value, "09:30");
assert.equal(validateControl(tm), true);
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node test failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}"

    # Verify Time and Pay has no createMoreMenu clipping and Calendar/Time&Pay avoid raw .append(..., null)
    tp_src = (V2_DIR / "frontend" / "js" / "screens" / "admin_time_pay.js").read_text(encoding="utf-8")
    assert "createMoreMenu" not in tp_src
    assert "Cancel leave" in tp_src
    assert "Copy these shifts to other staff" in tp_src
    assert "No shifts configured. Add a shift to enable booking." in tp_src
    assert "table-flow" in tp_src
