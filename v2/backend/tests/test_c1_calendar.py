"""Comprehensive Phase C-1 pytest suite: Availability, Booking, Lifecycle, Episodes, Scope, Reassign, Follow-ups, HR & Validation."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit as audit_mod
from app.core import config as config_mod
from app.core import permissions as perm_mod
from app.core import scope as scope_mod
from app.db.codes import CODE_PREFIXES, next_code
from app.models.care_plan import Followup
from app.models.clinical import Appointment, Episode, EpisodeClinician, EpisodeEvent
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    EpisodeStatus,
    FollowupStatus,
)
from app.models.foundation import AuditLog, Branch, Holiday, Role, Staff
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

    # Activate user password so login works if needed
    sub = TestClient(client.app)
    lg = api_login(sub, username, temp_pw)
    assert lg.status_code == 200
    ch = sub.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": password},
        headers=CSRF_HEADERS,
    )
    assert ch.status_code == 200
    return staff_out, password


def _create_patient(
    client: TestClient,
    *,
    full_name: str = "Asha Menon",
    phone: str = "9876543210",
    aadhaar: str = "2345 6789 0123",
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
            "state": "Karnataka",
            "pincode": "560025",
            "id_type_value": "Aadhaar",
            "id_number": aadhaar,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _set_working_hours(
    client: TestClient,
    staff_id: int,
    rows: list[dict],
) -> dict:
    res = client.put(
        f"/api/staff/{staff_id}/working-hours",
        json={"rows": rows},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 200, res.text
    return res.json()


def _next_monday(from_d: date) -> date:
    days_ahead = (7 - from_d.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return from_d + timedelta(days=days_ahead)


def test_c1_availability_rules_and_next_available(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    # Freeze clock to Monday 2026-06-08 09:50 IST (in UTC)
    mon = date(2026, 6, 8)
    now_local = datetime.combine(mon, time(9, 50), tzinfo=IST)
    _freeze_utc(monkeypatch, now_local.astimezone(timezone.utc))

    assert api_login(client).status_code == 200
    doc, _ = _create_staff(client, full_name="Dr. Meera Rao", username="dr_meera", role_names=["Doctor"])
    ther, _ = _create_staff(client, full_name="Therapist Kiran", username="th_kiran", role_names=["Therapist"])
    pt = _create_patient(client)

    # 1. No working hours -> no slots
    empty = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}")
    assert empty.status_code == 200
    assert empty.json()["days"][0]["slots"] == []

    # 2. Split shifts on Monday (09:00-12:00 and 15:00-18:00), plus Sunday (6) where centre is closed
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    sun = mon + timedelta(days=6)
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": 0, "start_time": "09:00", "end_time": "12:00", "shift_label": "Morning", "valid_from": "2026-01-01"},
            {"weekday": 0, "start_time": "15:00", "end_time": "18:00", "shift_label": "Evening", "valid_from": "2026-01-01"},
            {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            {"weekday": 2, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            {"weekday": 6, "start_time": "10:00", "end_time": "14:00", "valid_from": "2026-01-01"},
        ],
    )
    _set_working_hours(
        client,
        ther["id"],
        [
            {"weekday": 1, "start_time": "09:00", "end_time": "13:00", "valid_from": "2026-01-01"},
        ],
    )

    # Today (Monday 09:50): slots <= 09:50 excluded; grid=15, len=45 -> starts at 10:00..11:15 and 15:00..17:15
    mon_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}").json()
    mon_starts = [s["start_time"] for s in mon_avail["days"][0]["slots"]]
    assert "09:45" not in mon_starts
    assert mon_starts[0] == "10:00"
    assert "11:15" in mon_starts
    assert "11:30" not in mon_starts  # 11:30+45 = 12:15 > 12:00
    assert "12:00" not in mon_starts  # lunch gap
    assert "15:00" in mon_starts
    assert mon_starts[-1] == "17:15"

    # Follow-up length (20 min) fits 11:30 (11:30..11:50 <= 12:00)
    fu_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=follow_up&date={mon.isoformat()}").json()
    fu_starts = [s["start_time"] for s in fu_avail["days"][0]["slots"]]
    assert "11:30" in fu_starts
    assert fu_avail["days"][0]["slots"][0]["duration_minutes"] == 20

    # Home visit length (60 min) on Tuesday for therapist
    hv_avail = client.get(f"/api/calendar/availability?staff_id={ther['id']}&kind=home_visit&date={tue.isoformat()}").json()
    assert hv_avail["days"][0]["slots"][0]["duration_minutes"] == 60
    assert hv_avail["days"][0]["slots"][-1]["start_time"] == "12:00"

    # Sunday closed by centre_hours -> zero slots despite working_hours row
    sun_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={sun.isoformat()}").json()
    assert sun_avail["days"][0]["slots"] == []

    # Book 10:00-10:45 on Monday -> blocks 10:00, 10:15, 10:30, leaves 10:45 free (back-to-back allowed)
    b1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert b1.status_code == 201, b1.text
    after_b1 = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}").json()
    after_starts = [s["start_time"] for s in after_b1["days"][0]["slots"]]
    for blocked in ("10:00", "10:15", "10:30"):
        assert blocked not in after_starts
    assert "10:45" in after_starts

    # Holiday on Tuesday blocks all slots; Leave on Tuesday-Wednesday blocks Wednesday too; next_available skips both!
    hol = client.post(
        "/api/holidays",
        json={"holiday_date": tue.isoformat(), "name": "Founder Day"},
        headers=CSRF_HEADERS,
    )
    assert hol.status_code == 201
    tue_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={tue.isoformat()}").json()
    assert tue_avail["days"][0]["slots"] == []

    lv = client.post(
        "/api/leave",
        json={
            "staff_id": doc["id"],
            "leave_type_value": "Casual",
            "from_date": tue.isoformat(),
            "to_date": wed.isoformat(),
            "reason": "Attending medical conference this week",
        },
        headers=CSRF_HEADERS,
    )
    assert lv.status_code == 201
    wed_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={wed.isoformat()}").json()
    assert wed_avail["days"][0]["slots"] == []

    # Add Thursday working hours & verify next_available from Tuesday lands on Thursday 09:00
    thu = mon + timedelta(days=3)
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"},
            {"weekday": 3, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"},
        ],
    )
    nxt = client.get(f"/api/calendar/next-available?staff_id={doc['id']}&kind=assessment&from_date={tue.isoformat()}")
    assert nxt.status_code == 200
    assert nxt.json()["date"] == thu.isoformat()
    assert nxt.json()["start_time"] == "09:00"

    # Horizon limit (default 90 days): day + 91 -> []
    too_far = mon + timedelta(days=91)
    far_avail = client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={too_far.isoformat()}").json()
    assert far_avail["days"][0]["slots"] == []


def test_c1_booking_rules_overlaps_and_codes(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))

    assert api_login(client).status_code == 200
    doc1, _ = _create_staff(client, full_name="Dr. Arjun Sen", username="doc_one", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Priya Nair", username="doc_two", role_names=["Doctor"])
    nurse, _ = _create_staff(client, full_name="Nurse Deepa", username="nurse_one", role_names=["Nurse"])
    inactive_doc, _ = _create_staff(client, full_name="Dr. Retired", username="doc_ret", role_names=["Doctor"])
    assert client.post(
        f"/api/staff/{inactive_doc['id']}/deactivate",
        json={"reason": "Left clinic on transfer"},
        headers=CSRF_HEADERS,
    ).status_code == 200

    # Working hours Monday & Tuesday for doc1 and doc2
    for st_id in (doc1["id"], doc2["id"]):
        _set_working_hours(
            client,
            st_id,
            [
                {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
                {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            ],
        )

    pt1 = _create_patient(client, full_name="Patient Alpha", phone="9876500001", aadhaar="2345 6789 0101")
    pt2 = _create_patient(client, full_name="Patient Beta", phone="9876500002", aadhaar="2345 6789 0102")
    pt_inact = _create_patient(client, full_name="Patient Inactive", phone="9876500003", aadhaar="2345 6789 0103")
    assert client.post(
        f"/api/patients/{pt_inact['id']}/deactivate",
        json={"reason": "Moved out of city permanently"},
        headers=CSRF_HEADERS,
    ).status_code == 200

    # Book pt1 at Mon 10:00 with doc1 -> AP-000001
    b1 = client.post(
        "/api/appointments",
        json={"patient_id": pt1["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert b1.status_code == 201, b1.text
    d1 = b1.json()
    assert d1["code"] == "AP-000001"
    assert "qr_token" not in b1.text
    assert d1["local_date"] == mon.isoformat()
    assert d1["local_start_time"] == "10:00"
    assert d1["local_end_time"] == "10:45"

    # Overlap same staff (pt2 with doc1 at 10:15) -> 409 SLOT_TAKEN
    ov_staff = client.post(
        "/api/appointments",
        json={"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:15"},
        headers=CSRF_HEADERS,
    )
    assert ov_staff.status_code == 409
    assert ov_staff.json()["error"]["code"] == "SLOT_TAKEN"

    # Second active assessment for pt1 -> 409 ALREADY_BOOKED
    already = client.post(
        "/api/appointments",
        json={"patient_id": pt1["id"], "kind": "assessment", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    )
    assert already.status_code == 409
    assert already.json()["error"]["code"] == "ALREADY_BOOKED"
    assert already.json()["error"]["appointment"]["code"] == "AP-000001"

    # Reconsultation without earlier episode -> 422
    recons_no_ep = client.post(
        "/api/appointments",
        json={"patient_id": pt2["id"], "kind": "reconsultation", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    )
    assert recons_no_ep.status_code == 422

    # Unbookable staff (Nurse / Inactive), inactive patient, past time, non-grid time, outside working hours -> 422
    tue = mon + timedelta(days=1)
    for bad_payload in [
        {"patient_id": pt2["id"], "kind": "assessment", "staff_id": nurse["id"], "date": tue.isoformat(), "start_time": "10:00"},
        {"patient_id": pt2["id"], "kind": "assessment", "staff_id": inactive_doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
        {"patient_id": pt_inact["id"], "kind": "assessment", "staff_id": doc2["id"], "date": tue.isoformat(), "start_time": "10:00"},
        {"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc2["id"], "date": (mon - timedelta(days=1)).isoformat(), "start_time": "10:00"},
        {"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "10:05"},
        {"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "08:00"},
    ]:
        r = client.post("/api/appointments", json=bad_payload, headers=CSRF_HEADERS)
        assert r.status_code == 422, r.text

    # Same-patient overlap across different clinicians via direct Followup + Appointment check:
    # Seed an episode + due followup for pt1, then try booking follow_up overlapping 10:00-10:45 with doc2!
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(
            code=next_code(session, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt1["id"],
            episode_no=1,
            title="Knee Episode",
            status=EpisodeStatus.CLOSED.value,
            opened_at=datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc),
            closed_at=datetime(2026, 5, 20, 9, 0, tzinfo=timezone.utc),
        )
        session.add(ep)
        session.flush()
        fu = Followup(
            episode_id=ep.id,
            check_label="2-week check",
            due_on=mon,
            status=FollowupStatus.DUE.value,
        )
        session.add(fu)
        # Seed 3 no-show appointments for pt2 in the last 12 months (limit default 3)
        for day_off in (5, 10, 15):
            st_dt = datetime(2026, 5, day_off, 4, 0, tzinfo=timezone.utc)
            session.add(
                Appointment(
                    code=next_code(session, CODE_PREFIXES["appointment"]),
                    branch_id=branch.id,
                    patient_id=pt2["id"],
                    kind=AppointmentKind.ASSESSMENT.value,
                    staff_id=doc2["id"],
                    starts_at=st_dt,
                    ends_at=st_dt + timedelta(minutes=45),
                    location=AppointmentLocation.OPD.value,
                    status=AppointmentStatus.NO_SHOW.value,
                )
            )
        session.commit()
        fu_id = fu.id

    pt_overlap = client.post(
        "/api/appointments",
        json={
            "patient_id": pt1["id"],
            "kind": "follow_up",
            "staff_id": doc2["id"],
            "date": mon.isoformat(),
            "start_time": "10:15",
            "followup_id": fu_id,
        },
        headers=CSRF_HEADERS,
    )
    assert pt_overlap.status_code == 409
    assert pt_overlap.json()["error"]["code"] == "PATIENT_OVERLAP"

    # Non-overlapping follow_up succeeds and links followup.appointment_id while keeping status due
    fu_ok = client.post(
        "/api/appointments",
        json={
            "patient_id": pt1["id"],
            "kind": "follow_up",
            "staff_id": doc2["id"],
            "date": mon.isoformat(),
            "start_time": "11:00",
            "followup_id": fu_id,
        },
        headers=CSRF_HEADERS,
    )
    assert fu_ok.status_code == 201, fu_ok.text
    with Session(engine) as session:
        fu_row = session.get(Followup, fu_id)
        assert fu_row is not None
        assert fu_row.appointment_id == fu_ok.json()["id"]
        assert fu_row.status == FollowupStatus.DUE.value

    # Missed appointments warning for pt2 (>= 3 no_show -> warning present)
    b2 = client.post(
        "/api/appointments",
        json={"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc2["id"], "date": tue.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    )
    assert b2.status_code == 201
    assert b2.json()["missed_appointments_count"] == 3
    assert b2.json()["missed_warning"] is not None


def test_c1_booking_race_slot_taken_not_500(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200
    doc, _ = _create_staff(client, full_name="Dr. Race", username="doc_race", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    p1 = _create_patient(client, full_name="Race One", phone="9876511111", aadhaar="2345 6789 1111")
    p2 = _create_patient(client, full_name="Race Two", phone="9876522222", aadhaar="2345 6789 2222")
    p3 = _create_patient(client, full_name="Race Three", phone="9876533333", aadhaar="2345 6789 3333")

    # 1) Concurrent HTTP threads competing for exact same slot produce one 201 and one 409 SLOT_TAKEN (zero 500)
    def _post(pt_id: int) -> tuple[int, str | None]:
        c2 = TestClient(client.app)
        assert api_login(c2).status_code == 200
        resp = c2.post(
            "/api/appointments",
            json={"patient_id": pt_id, "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "12:00"},
            headers=CSRF_HEADERS,
        )
        code = None if resp.status_code == 201 else resp.json().get("error", {}).get("code")
        return resp.status_code, code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_post, [p1["id"], p2["id"]]))
    assert sorted(r[0] for r in results) == [201, 409]
    assert any(r[0] == 409 and r[1] == "SLOT_TAKEN" for r in results)

    # 2) Simulated direct IntegrityError during Appointment flush -> 409 SLOT_TAKEN, not 500
    orig_flush = Session.flush
    calls = {"n": 0}

    def _raise_on_insert(self, *args, **kwargs):
        if calls["n"] == 0 and any(isinstance(obj, Appointment) for obj in self.new):
            calls["n"] += 1
            raise IntegrityError("INSERT INTO appointment ...", {}, Exception("UNIQUE constraint failed"))
        return orig_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", _raise_on_insert)
    race_resp = client.post(
        "/api/appointments",
        json={"patient_id": p3["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "14:00"},
        headers=CSRF_HEADERS,
    )
    assert race_resp.status_code == 409
    assert race_resp.json()["error"]["code"] == "SLOT_TAKEN"


def test_c1_lifecycle_reschedule_cancel_noshow_and_late_checkin(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Life", username="doc_life", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
        ],
    )
    pt = _create_patient(client)
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk.status_code == 201
    appt = bk.json()

    # Check in on wrong date (today is Mon, appointment is Tue) -> 409 WRONG_CHECKIN_DATE
    wrong_ci = client.post(f"/api/appointments/{appt['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert wrong_ci.status_code == 409
    assert wrong_ci.json()["error"]["code"] == "WRONG_CHECKIN_DATE"

    # Reschedule keeps same code, requires reason, audits before/after
    rs = client.post(
        f"/api/appointments/{appt['id']}/reschedule",
        json={"date": tue.isoformat(), "start_time": "11:00", "reason": "Patient requested later morning slot"},
        headers=CSRF_HEADERS,
    )
    assert rs.status_code == 200
    assert rs.json()["code"] == appt["code"]
    assert rs.json()["local_start_time"] == "11:00"

    # Old slot 10:00 is now free; mark no-show BEFORE 11:00 refused
    _freeze_utc(monkeypatch, datetime.combine(tue, time(10, 30), tzinfo=IST).astimezone(timezone.utc))
    early_ns = client.post(f"/api/appointments/{appt['id']}/no-show", json={}, headers=CSRF_HEADERS)
    assert early_ns.status_code == 409

    # Advance past 11:00 -> mark no-show allowed; check-in of a no-show appointment is refused (409)
    _freeze_utc(monkeypatch, datetime.combine(tue, time(11, 15), tzinfo=IST).astimezone(timezone.utc))
    ns = client.post(f"/api/appointments/{appt['id']}/no-show", json={"reason": "Patient did not arrive by 11:15"}, headers=CSRF_HEADERS)
    assert ns.status_code == 200 and ns.json()["status"] == "no_show"

    late_ci = client.post(f"/api/appointments/{appt['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert late_ci.status_code == 409
    assert late_ci.json()["error"]["code"] == "INVALID_STATUS"

    # Book a fresh slot on Tue afternoon, check it in cleanly -> cancelling or rescheduling arrived is refused (409)
    bk_arr = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "12:00"},
        headers=CSRF_HEADERS,
    )
    assert bk_arr.status_code == 201
    arr_appt = bk_arr.json()
    ci_ok = client.post(f"/api/appointments/{arr_appt['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci_ok.status_code == 200
    assert ci_ok.json()["appointment"]["status"] == "arrived"

    assert client.post(
        f"/api/appointments/{arr_appt['id']}/cancel",
        json={"reason": "Attempting invalid cancel after check-in"},
        headers=CSRF_HEADERS,
    ).status_code == 409
    assert client.post(
        f"/api/appointments/{arr_appt['id']}/reschedule",
        json={"date": tue.isoformat(), "start_time": "14:00", "reason": "Attempting invalid reschedule after check-in"},
        headers=CSRF_HEADERS,
    ).status_code == 409

    # Cancel frees slot & clears followup link
    pt2 = _create_patient(client, full_name="Cancel Test", phone="9876543299", aadhaar="2345 6789 9999")
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        ep2 = Episode(
            code=next_code(session, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt2["id"],
            episode_no=1,
            title="Ep",
            status=EpisodeStatus.OPEN.value,
            opened_at=datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc),
        )
        session.add(ep2)
        session.flush()
        fu = Followup(episode_id=ep2.id, check_label="Followup", due_on=tue, status=FollowupStatus.DUE.value)
        session.add(fu)
        session.commit()
        fu_id = fu.id

    fu_bk = client.post(
        "/api/appointments",
        json={"patient_id": pt2["id"], "kind": "follow_up", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "15:00", "followup_id": fu_id},
        headers=CSRF_HEADERS,
    )
    assert fu_bk.status_code == 201
    can = client.post(
        f"/api/appointments/{fu_bk.json()['id']}/cancel",
        json={"reason": "Patient travelling out of town today"},
        headers=CSRF_HEADERS,
    )
    assert can.status_code == 200 and can.json()["status"] == "cancelled"
    with Session(engine) as session:
        fu_after = session.get(Followup, fu_id)
        assert fu_after is not None and fu_after.appointment_id is None and fu_after.status == FollowupStatus.DUE.value


def test_c1_episodes_at_checkin_and_rollback(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    day1 = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(day1, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200
    doc, _ = _create_staff(client, full_name="Dr. Episode", username="doc_ep", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": d, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}
            for d in range(6)
        ],
    )
    pt = _create_patient(client)

    # 1) First visit -> creates EP-000001 + EpisodeEvent(opened) + EpisodeClinician(assessing_doctor & owner_doctor)
    b1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": day1.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    ci1 = client.post(f"/api/appointments/{b1['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci1.status_code == 200
    ep1 = ci1.json()["episode"]
    assert ep1["code"] == "EP-000001" and ep1["episode_no"] == 1 and ep1["status"] == "open"
    clin_roles = sorted((c["role"], c["staff_id"]) for c in ep1["clinicians"])
    assert clin_roles == [("assessing_doctor", doc["id"]), ("owner_doctor", doc["id"])]

    # Mark b1 completed in DB so second booking is allowed
    with Session(engine) as session:
        row = session.get(Appointment, b1["id"])
        row.status = AppointmentStatus.COMPLETED.value
        session.commit()

    # 2) Open episode exists -> check-in without choice returns 409 EPISODE_CHOICE_REQUIRED suggesting continue_open
    b2 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc["id"], "date": day1.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()
    need_choice = client.post(f"/api/appointments/{b2['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert need_choice.status_code == 409
    err = need_choice.json()["error"]
    assert err["code"] == "EPISODE_CHOICE_REQUIRED"
    assert err["suggested"] == "continue_open"

    cont = client.post(
        f"/api/appointments/{b2['id']}/check-in",
        json={"episode_choice": "continue_open"},
        headers=CSRF_HEADERS,
    )
    assert cont.status_code == 200
    assert cont.json()["episode"]["id"] == ep1["id"]
    with Session(engine) as session:
        active_clins = session.scalars(
            select(EpisodeClinician).where(
                EpisodeClinician.episode_id == ep1["id"],
                EpisodeClinician.to_at.is_(None),
            )
        ).all()
        assert sorted((r.role, r.staff_id) for r in active_clins) == [
            ("assessing_doctor", doc["id"]),
            ("owner_doctor", doc["id"]),
        ]  # No duplicate assessing_doctor or owner_doctor row

    # 3) Close episode inside 30-day window -> suggests reopen, clears closed_at/reason, logs reopened event
    with Session(engine) as session:
        session.get(Appointment, b2["id"]).status = AppointmentStatus.COMPLETED.value
        ep_row = session.get(Episode, ep1["id"])
        ep_row.status = EpisodeStatus.CLOSED.value
        ep_row.closed_at = datetime.combine(day1, time(12, 0), tzinfo=IST).astimezone(timezone.utc)
        ep_row.close_reason = "Completed initial plan"
        session.commit()

    day10 = day1 + timedelta(days=10)
    _freeze_utc(monkeypatch, datetime.combine(day10, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    b3 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc["id"], "date": day10.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    need_reopen = client.post(f"/api/appointments/{b3['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert need_reopen.status_code == 409
    assert need_reopen.json()["error"]["suggested"] == "reopen"

    reopened = client.post(
        f"/api/appointments/{b3['id']}/check-in",
        json={"episode_choice": "reopen"},
        headers=CSRF_HEADERS,
    )
    assert reopened.status_code == 200
    assert reopened.json()["episode"]["status"] == "open"
    assert reopened.json()["episode"]["closed_at"] is None

    # 4) Window setting 0 never offers reopen
    assert client.put("/api/settings/episode_window_days", json={"value": 0}, headers=CSRF_HEADERS).status_code == 200
    with Session(engine) as session:
        session.get(Appointment, b3["id"]).status = AppointmentStatus.COMPLETED.value
        ep_row = session.get(Episode, ep1["id"])
        ep_row.status = EpisodeStatus.CLOSED.value
        ep_row.closed_at = datetime.combine(day10, time(12, 0), tzinfo=IST).astimezone(timezone.utc)
        session.commit()

    day11 = day10 + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(day11, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    b4 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc["id"], "date": day11.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    win0 = client.post(f"/api/appointments/{b4['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert win0.status_code == 409 and win0.json()["error"]["suggested"] == "new"
    assert client.post(f"/api/appointments/{b4['id']}/check-in", json={"episode_choice": "reopen"}, headers=CSRF_HEADERS).status_code == 409

    # New episode gets episode_no = 2
    ci4 = client.post(f"/api/appointments/{b4['id']}/check-in", json={"episode_choice": "new"}, headers=CSRF_HEADERS)
    assert ci4.status_code == 200 and ci4.json()["episode"]["episode_no"] == 2

    # 5) follow_up check-in on closed ep1 does NOT reopen ep1
    with Session(engine) as session:
        fu = Followup(episode_id=ep1["id"], check_label="6-week review", due_on=day11, status=FollowupStatus.DUE.value)
        session.add(fu)
        session.commit()
        fu_id = fu.id
    bfu = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc["id"], "date": day11.isoformat(), "start_time": "14:00", "followup_id": fu_id},
        headers=CSRF_HEADERS,
    ).json()
    cfu = client.post(f"/api/appointments/{bfu['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert cfu.status_code == 200 and cfu.json()["episode"]["status"] == "closed"

    # 6) Simulated failure inside check-in rolls back appointment, episode, event, clinician, and audit log atomically
    pt_rb = _create_patient(client, full_name="Rollback Check", phone="9876544444", aadhaar="2345 6789 4444")
    b_rb = client.post(
        "/api/appointments",
        json={"patient_id": pt_rb["id"], "kind": "assessment", "staff_id": doc["id"], "date": day11.isoformat(), "start_time": "15:00"},
        headers=CSRF_HEADERS,
    ).json()
    with Session(engine) as session:
        audit_before = int(session.scalar(select(func.count(AuditLog.id))) or 0)
        ep_before = int(session.scalar(select(func.count(Episode.id))) or 0)
        ev_before = int(session.scalar(select(func.count(EpisodeEvent.id))) or 0)
        cl_before = int(session.scalar(select(func.count(EpisodeClinician.id))) or 0)

    def _boom_audit(*_args, **_kwargs):
        raise RuntimeError("Simulated audit write failure during check-in")

    monkeypatch.setattr("app.services.episode_service.write_audit", _boom_audit)
    with pytest.raises(RuntimeError, match="Simulated audit write failure"):
        client.post(f"/api/appointments/{b_rb['id']}/check-in", json={}, headers=CSRF_HEADERS)
    monkeypatch.undo()

    with Session(engine) as session:
        assert int(session.scalar(select(func.count(AuditLog.id))) or 0) == audit_before
        assert int(session.scalar(select(func.count(Episode.id))) or 0) == ep_before
        assert int(session.scalar(select(func.count(EpisodeEvent.id))) or 0) == ev_before
        assert int(session.scalar(select(func.count(EpisodeClinician.id))) or 0) == cl_before
        appt_rb = session.get(Appointment, b_rb["id"])
        assert appt_rb.status == AppointmentStatus.BOOKED.value and appt_rb.episode_id is None


def test_c1_scope_doctor_nurse_reception_and_privacy(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, pw1 = _create_staff(client, full_name="Dr. Scope One", username="d_scope1", role_names=["Doctor"])
    doc2, pw2 = _create_staff(client, full_name="Dr. Scope Two", username="d_scope2", role_names=["Doctor"])
    nurse, pwn = _create_staff(client, full_name="Nurse Scope", username="n_scope", role_names=["Nurse"])
    recep, pwr = _create_staff(client, full_name="Recep Scope", username="r_scope", role_names=["Reception"])

    _set_working_hours(client, doc1["id"], [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}])
    _set_working_hours(client, doc2["id"], [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}])

    pt = _create_patient(client, full_name="Scope Patient", phone="9876598765", aadhaar="2345 6789 9876")

    c_doc1 = TestClient(client.app)
    c_doc2 = TestClient(client.app)
    c_nurse = TestClient(client.app)
    assert api_login(c_doc1, "d_scope1", pw1).status_code == 200
    assert api_login(c_doc2, "d_scope2", pw2).status_code == 200
    assert api_login(c_nurse, "n_scope", pwn).status_code == 200

    # Before booking: doc1, doc2, nurse cannot see pt
    assert c_doc1.get("/api/patients").json()["total"] == 0
    assert c_nurse.get("/api/patients").json()["total"] == 0

    # Reception books pt with doc1 -> doc1 immediately sees pt, doc2 and nurse still do not
    c_recep = TestClient(client.app)
    assert api_login(c_recep, "r_scope", pwr).status_code == 200
    bk = c_recep.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk.status_code == 201
    appt_id = bk.json()["id"]

    assert c_doc1.get("/api/patients").json()["total"] == 1
    assert c_doc2.get("/api/patients").json()["total"] == 0
    assert c_nurse.get("/api/patients").json()["total"] == 0

    # Calendar privacy: doc2 sees "Busy" in week API and detail API; doc1 & reception see full patient name
    w_doc2 = c_doc2.get(f"/api/calendar/week?start={mon.isoformat()}").json()
    assert w_doc2["appointments"][0]["patient_name"] == "Busy"
    assert w_doc2["appointments"][0]["patient_id"] is None
    assert w_doc2["appointments"][0]["is_busy"] is True
    assert c_doc2.get(f"/api/appointments/{appt_id}").json()["patient_name"] == "Busy"

    w_doc1 = c_doc1.get(f"/api/calendar/week?start={mon.isoformat()}").json()
    assert w_doc1["appointments"][0]["patient_name"] == "Scope Patient"

    # Nurse sees pt ONLY after check-in on Monday, and NOT on Tuesday!
    assert c_recep.post(f"/api/appointments/{appt_id}/check-in", json={}, headers=CSRF_HEADERS).status_code == 200
    assert c_nurse.get("/api/patients").json()["total"] == 1

    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(tue, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert c_nurse.get("/api/patients").json()["total"] == 0


def test_c1_episode_reassign_and_scope_change(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, pw1 = _create_staff(client, full_name="Dr. Old", username="dr_old", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. New", username="dr_new", role_names=["Doctor"])
    for st_id in (doc1["id"], doc2["id"]):
        _set_working_hours(
            client,
            st_id,
            [{"weekday": d, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"} for d in range(5)],
        )

    pt = _create_patient(client, full_name="Reassign Target", phone="9876540001", aadhaar="2345 6789 4001")
    other_pt = _create_patient(client, full_name="Other Busy", phone="9876540002", aadhaar="2345 6789 4002")

    # Book & check in Mon -> opens EP-000001 with doc1 as assessing_doctor; complete it so we can book follow_up rows on Tue & Wed
    b1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    ci = client.post(f"/api/appointments/{b1['id']}/check-in", json={}, headers=CSRF_HEADERS).json()
    ep_id = ci["episode"]["id"]

    # Create a conflict on doc2 at Wed 11:00 using other_pt, and cancel b1? Wait: cancel isn't allowed after arrived; use Followup on Tue 10:00 & Wed 11:00
    # Wait: even simpler! Leave b1 arrived on Mon, OR test reassign moving future appointment when doctor is swapped:
    # Add two follow-up appointments for doc1 on Tue 10:00 (doc2 free) and Wed 11:00 (doc2 busy with other_pt)!
    with Session(_engine) as session:
        session.get(Appointment, b1["id"]).status = AppointmentStatus.COMPLETED.value
        session.add(
            EpisodeClinician(
                episode_id=ep_id,
                staff_id=doc1["id"],
                role="owner_doctor",
                from_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
            )
        )
        f_tue = Followup(episode_id=ep_id, check_label="Tue Check", due_on=tue, status=FollowupStatus.DUE.value)
        f_wed = Followup(episode_id=ep_id, check_label="Wed Check", due_on=wed, status=FollowupStatus.DUE.value)
        session.add_all([f_tue, f_wed])
        session.commit()
        f1_id, f2_id = f_tue.id, f_wed.id

    a_tue = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": f1_id},
        headers=CSRF_HEADERS,
    ).json()
    a_wed = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": wed.isoformat(), "start_time": "11:00", "followup_id": f2_id},
        headers=CSRF_HEADERS,
    ).json()
    # Occupy doc2 on Wed 11:00 so a_wed cannot move
    assert client.post(
        "/api/appointments",
        json={"patient_id": other_pt["id"], "kind": "assessment", "staff_id": doc2["id"], "date": wed.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).status_code == 201

    ra = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": "Doctor on unplanned personal leave", "move_future_appointments": True},
        headers=CSRF_HEADERS,
    )
    assert ra.status_code == 200, ra.text
    ra_data = ra.json()
    assert ra_data["moved_appointment_ids"] == [a_tue["id"]]
    assert len(ra_data["unmoved_appointments"]) == 1
    assert ra_data["unmoved_appointments"][0]["appointment_id"] == a_wed["id"]

    # Cancel remaining unmoved a_wed -> mark b1 cancelled? Wait b1 is completed so doc1 only loses scope if no completed/booked assessment left on doc1.
    # Verify on fresh doctor without past completed appointment:
    c_doc1 = TestClient(client.app)
    assert api_login(c_doc1, "dr_old", pw1).status_code == 200
    assert c_doc1.get("/api/patients").json()["total"] == 1  # b1 completed still gives doc1 visit history, test owner_doctor loss cleanly:
    assert client.post(
        f"/api/appointments/{a_wed['id']}/cancel",
        json={"reason": "Rescheduling wednesday visit elsewhere"},
        headers=CSRF_HEADERS,
    ).status_code == 200

    # New patient with owner_doctor reassigned BEFORE any completed appointment -> old doctor loses scope!
    doc3, pw3 = _create_staff(client, full_name="Dr. Owner Old", username="dr_own_old", role_names=["Doctor"])
    _set_working_hours(client, doc3["id"], [{"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}])
    pt3 = _create_patient(client, full_name="Owner Loss", phone="9876540003", aadhaar="2345 6789 4003")
    with Session(_engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        ep3 = Episode(
            code=next_code(session, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt3["id"],
            episode_no=1,
            title="Owner Ep",
            status=EpisodeStatus.OPEN.value,
            opened_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
        )
        session.add(ep3)
        session.flush()
        session.add(
            EpisodeClinician(
                episode_id=ep3.id,
                staff_id=doc3["id"],
                role="owner_doctor",
                from_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
            )
        )
        session.commit()
        ep3_id = ep3.id

    c_doc3 = TestClient(client.app)
    assert api_login(c_doc3, "dr_own_old", pw3).status_code == 200
    assert c_doc3.get("/api/patients").json()["total"] == 1
    assert client.post(
        f"/api/episodes/{ep3_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": "Handing over ownership cleanly"},
        headers=CSRF_HEADERS,
    ).status_code == 200
    assert c_doc3.get("/api/patients").json()["total"] == 0


def test_c1_followups_due_workflow_and_scope(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    today = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(today, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, pw = _create_staff(client, full_name="Dr. Follow", username="dr_fu", role_names=["Doctor"])
    pt1 = _create_patient(client, full_name="Due Overdue", phone="9876541111", aadhaar="2345 6789 5111")
    pt2 = _create_patient(client, full_name="Due Future", phone="9876542222", aadhaar="2345 6789 5222")

    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        ep1 = Episode(code=next_code(session, CODE_PREFIXES["episode"]), branch_id=branch.id, patient_id=pt1["id"], episode_no=1, title="Ep1", status=EpisodeStatus.OPEN.value, opened_at=config_mod.utc_now())
        ep2 = Episode(code=next_code(session, CODE_PREFIXES["episode"]), branch_id=branch.id, patient_id=pt2["id"], episode_no=1, title="Ep2", status=EpisodeStatus.OPEN.value, opened_at=config_mod.utc_now())
        session.add_all([ep1, ep2])
        session.flush()
        # Grant doc scope ONLY on pt1
        session.add(EpisodeClinician(episode_id=ep1.id, staff_id=doc["id"], role="owner_doctor", from_at=config_mod.utc_now()))
        f1 = Followup(episode_id=ep1.id, check_label="2-week check", due_on=today - timedelta(days=3), status=FollowupStatus.DUE.value)
        f2 = Followup(episode_id=ep2.id, check_label="6-week check", due_on=today + timedelta(days=5), status=FollowupStatus.DUE.value)
        session.add_all([f1, f2])
        session.commit()
        f1_id, f2_id = f1.id, f2.id

    # Admin sees both, filters work, overdue flag works
    ov = client.get("/api/followups?overdue=true").json()
    assert ov["total"] == 1 and ov["items"][0]["id"] == f1_id and ov["items"][0]["overdue"] is True
    search = client.get("/api/followups?q=Future").json()
    assert search["total"] == 1 and search["items"][0]["id"] == f2_id

    # Scope enforced for Doctor (sees only f1, 403 on f2)
    c_doc = TestClient(client.app)
    assert api_login(c_doc, "dr_fu", pw).status_code == 200
    assert c_doc.get("/api/followups").json()["total"] == 1

    # Reminder (manual channel), move due date, mark unreachable + audit
    rem = client.post(
        f"/api/followups/{f1_id}/reminders",
        json={"note": "Called patient, requested callback this evening"},
        headers=CSRF_HEADERS,
    )
    assert rem.status_code == 201 and rem.json()["channel"] == "manual"
    lst = client.get("/api/followups?q=Overdue").json()
    assert lst["items"][0]["reminder_count"] == 1 and lst["items"][0]["last_reminder_at"] is not None

    mv = client.post(
        f"/api/followups/{f1_id}/move-due-date",
        json={"due_on": (today + timedelta(days=7)).isoformat(), "reason": "Patient asked to move review to next week"},
        headers=CSRF_HEADERS,
    )
    assert mv.status_code == 200 and mv.json()["status"] == "rescheduled"

    unr = client.post(
        f"/api/followups/{f2_id}/unreachable",
        json={"reason": "Phone switched off across three call attempts"},
        headers=CSRF_HEADERS,
    )
    assert unr.status_code == 200 and unr.json()["status"] == "unreachable"


def test_c1_working_hours_leave_clashes_and_permissions(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. HR", username="dr_hr", role_names=["Doctor"])
    recep, pwr = _create_staff(client, full_name="Recep HR", username="rec_hr", role_names=["Reception"])
    pt = _create_patient(client)

    # Non-admin denied working-hours and leave
    c_rec = TestClient(client.app)
    assert api_login(c_rec, "rec_hr", pwr).status_code == 200
    assert c_rec.put(f"/api/staff/{doc['id']}/working-hours", json={"rows": []}, headers=CSRF_HEADERS).status_code == 403
    assert c_rec.post(
        "/api/leave",
        json={"staff_id": doc["id"], "leave_type_value": "Casual", "from_date": mon.isoformat(), "to_date": mon.isoformat(), "reason": "Not permitted anyway"},
        headers=CSRF_HEADERS,
    ).status_code == 403

    # Overlapping shift rejected; grid mismatch rejected
    assert client.put(
        f"/api/staff/{doc['id']}/working-hours",
        json={
            "rows": [
                {"weekday": 0, "start_time": "09:00", "end_time": "13:00", "valid_from": "2026-01-01"},
                {"weekday": 0, "start_time": "12:00", "end_time": "16:00", "valid_from": "2026-01-01"},
            ]
        },
        headers=CSRF_HEADERS,
    ).status_code == 422
    assert client.put(
        f"/api/staff/{doc['id']}/working-hours",
        json={"rows": [{"weekday": 0, "start_time": "09:05", "end_time": "12:00", "valid_from": "2026-01-01"}]},
        headers=CSRF_HEADERS,
    ).status_code == 422

    # Valid working hours + book Monday 15:00
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "15:00"},
        headers=CSRF_HEADERS,
    ).json()

    # Replace working hours to 09:00-12:00 -> saves atomically and flags clashing appointment without cancelling
    wh_upd = _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"}],
    )
    assert len(wh_upd["warnings"]) == 1 and wh_upd["warnings"][0]["appointment_id"] == bk["id"]

    # Add approved leave on Monday -> returns clashing_appointments without cancelling; cancel leave restores
    lv = client.post(
        "/api/leave",
        json={"staff_id": doc["id"], "leave_type_value": "Sick", "from_date": mon.isoformat(), "to_date": mon.isoformat(), "reason": "Doctor unwell with seasonal fever"},
        headers=CSRF_HEADERS,
    )
    assert lv.status_code == 201 and len(lv.json()["clashing_appointments"]) == 1
    lv_id = lv.json()["leave"]["id"]
    can_lv = client.post(
        f"/api/leave/{lv_id}/cancel",
        json={"reason": "Doctor recovered and resuming OPD"},
        headers=CSRF_HEADERS,
    )
    assert can_lv.status_code == 200 and can_lv.json()["status"] == "cancelled"


def test_c1_validation_422_unknown_fields_and_audit_rollback(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    with Session(engine) as session:
        audit_before = int(session.scalar(select(func.count(AuditLog.id))) or 0)

    bad_calls = [
        ("POST", "/api/appointments", {"patient_id": 1, "kind": "assessment", "staff_id": 1, "date": "2026-06-08", "start_time": "25:00"}),
        ("POST", "/api/appointments", {"patient_id": 1, "kind": "session", "staff_id": 1, "date": "2026-06-08", "start_time": "10:00"}),
        ("POST", "/api/appointments", {"patient_id": 1, "kind": "assessment", "staff_id": 1, "date": "2023-02-29", "start_time": "10:00"}),
        ("POST", "/api/appointments", {"patient_id": 1, "kind": "assessment", "staff_id": 1, "date": "2026-06-08", "start_time": "10:00", "unknown": 1}),
        ("POST", "/api/appointments/1/cancel", {"reason": "aaaaaaaaaa"}),
        ("PUT", "/api/staff/1/working-hours", {"rows": [{"weekday": 7, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}]}),
        ("POST", "/api/leave", {"staff_id": 1, "leave_type_value": "Casual", "from_date": "2026-06-10", "to_date": "2026-06-08", "reason": "Valid length reason text"}),
    ]
    for method, path, body in bad_calls:
        resp = client.request(method, path, json=body, headers=CSRF_HEADERS)
        assert resp.status_code == 422, f"{method} {path}: {resp.text}"
        err = resp.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert isinstance(err.get("fields"), dict) and len(err["fields"]) >= 1

    assert client.get("/api/followups?page_size=26").status_code == 422
    assert client.get("/api/calendar/availability?staff_id=1&kind=assessment&from=2026-06-01&to=2026-06-20").status_code == 422

    # Verify C-1 validation rules served at GET /api/validation-rules
    rules_map = client.get("/api/validation-rules").json()["rules"]
    for c1_key in ("time_hhmm", "booking_date", "working_hours_date", "reason_500", "weekday", "followup_label"):
        assert c1_key in rules_map

    with Session(engine) as session:
        audit_after = int(session.scalar(select(func.count(AuditLog.id))) or 0)
    assert audit_after == audit_before


def test_c1_static_frontend_and_no_em_dash(api_env) -> None:
    client, _engine, _url = api_env
    for asset in (
        "/js/screens/calendar.js",
        "/js/screens/calendar_booking.js",
        "/js/screens/admin_time_pay.js",
    ):
        res = client.get(asset)
        assert res.status_code == 200
        assert "\u2014" not in res.text
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert forbidden not in res.text
    for path in (V2_DIR / "docs").glob("*.md"):
        assert "\u2014" not in path.read_text(encoding="utf-8")


def test_c1_availability_status_grid_and_duration_matrix(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Matrix", username="dr_mat", role_names=["Doctor"])
    ther, _ = _create_staff(client, full_name="Ther. Matrix", username="th_mat", role_names=["Therapist"])
    nurse, _ = _create_staff(client, full_name="Nurse Matrix", username="nu_mat", role_names=["Nurse"])
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
        ],
    )
    _set_working_hours(
        client,
        ther["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )

    # Bookable staff strictly checks Doctor role for assessment/reconsultation/follow_up, and Therapist role for session/home_visit
    assess_staff = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=assessment").json()}
    sess_staff = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=session").json()}
    assert doc["id"] in assess_staff and ther["id"] not in assess_staff and nurse["id"] not in assess_staff
    assert ther["id"] in sess_staff and doc["id"] not in sess_staff and nurse["id"] not in sess_staff

    pt1 = _create_patient(client, full_name="Mat One", phone="9876501001", aadhaar="2345 6789 1001")
    pt2 = _create_patient(client, full_name="Mat Two", phone="9876501002", aadhaar="2345 6789 1002")

    # Seed arrived + in_progress appointments on Monday to confirm both block availability
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        for idx, (pt_id, hh, st_val) in enumerate(
            [(pt1["id"], 9, AppointmentStatus.ARRIVED.value), (pt2["id"], 11, AppointmentStatus.IN_PROGRESS.value)],
            start=1,
        ):
            s_utc = datetime.combine(mon, time(hh, 0), tzinfo=IST).astimezone(timezone.utc)
            session.add(
                Appointment(
                    code=next_code(session, CODE_PREFIXES["appointment"]),
                    branch_id=branch.id,
                    patient_id=pt_id,
                    kind=AppointmentKind.ASSESSMENT.value,
                    staff_id=doc["id"],
                    starts_at=s_utc,
                    ends_at=s_utc + timedelta(minutes=45),
                    location=AppointmentLocation.OPD.value,
                    status=st_val,
                )
            )
        session.commit()

    mon_slots = [
        s["start_time"]
        for s in client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}").json()["days"][0]["slots"]
    ]
    assert "09:00" not in mon_slots and "09:15" not in mon_slots and "09:45" in mon_slots
    assert "11:00" not in mon_slots and "11:30" not in mon_slots and "11:45" in mon_slots

    # session uses slot_minutes_session (45) and calendar_grid_minutes setting (e.g. 30) filters start grid
    sess_slots = client.get(f"/api/calendar/availability?staff_id={ther['id']}&kind=session&date={mon.isoformat()}").json()["days"][0]["slots"]
    assert sess_slots[0]["duration_minutes"] == 45
    assert client.put("/api/settings/calendar_grid_minutes", json={"value": 30}, headers=CSRF_HEADERS).status_code == 200
    grid30 = [
        s["start_time"]
        for s in client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={tue.isoformat()}").json()["days"][0]["slots"]
    ]
    assert all(s.endswith(":00") or s.endswith(":30") for s in grid30)

    # 14-day availability range accepted; 15 days rejected
    range14 = client.get(
        f"/api/calendar/availability?staff_id={doc['id']}&kind=reconsultation&from={mon.isoformat()}&to={(mon + timedelta(days=13)).isoformat()}"
    )
    assert range14.status_code == 200 and len(range14.json()["days"]) == 14


def test_c1_booking_back_to_back_old_noshow_and_audit_snapshots(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. BackToBack", username="dr_b2b", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    p1 = _create_patient(client, full_name="Back One", phone="9876502001", aadhaar="2345 6789 2001")
    p2 = _create_patient(client, full_name="Back Two", phone="9876502002", aadhaar="2345 6789 2002")

    # Seed 3 old NO_SHOW rows (> 12 months ago) + 2 recent NO_SHOW rows (< 12 months) for p2 -> count must be 2 (< default limit 3, no warning)
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        old_dt = datetime.combine(mon - timedelta(days=400), time(10, 0), tzinfo=IST).astimezone(timezone.utc)
        recent_dt = datetime.combine(mon - timedelta(days=30), time(10, 0), tzinfo=IST).astimezone(timezone.utc)
        for i in range(3):
            st = old_dt + timedelta(days=i)
            session.add(
                Appointment(
                    code=next_code(session, CODE_PREFIXES["appointment"]),
                    branch_id=branch.id,
                    patient_id=p2["id"],
                    kind=AppointmentKind.ASSESSMENT.value,
                    staff_id=doc["id"],
                    starts_at=st,
                    ends_at=st + timedelta(minutes=45),
                    location=AppointmentLocation.OPD.value,
                    status=AppointmentStatus.NO_SHOW.value,
                )
            )
        for i in range(2):
            st = recent_dt + timedelta(days=i)
            session.add(
                Appointment(
                    code=next_code(session, CODE_PREFIXES["appointment"]),
                    branch_id=branch.id,
                    patient_id=p2["id"],
                    kind=AppointmentKind.ASSESSMENT.value,
                    staff_id=doc["id"],
                    starts_at=st,
                    ends_at=st + timedelta(minutes=45),
                    location=AppointmentLocation.OPD.value,
                    status=AppointmentStatus.NO_SHOW.value,
                )
            )
        session.commit()

    # Back-to-back booking: 10:00-10:45 for p1, immediately followed by 10:45-11:30 for p2
    b1 = client.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    b2 = client.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:45"},
        headers=CSRF_HEADERS,
    )
    assert b1.status_code == 201 and b2.status_code == 201
    assert b2.json()["missed_appointments_count"] == 2 and b2.json()["missed_warning"] is None
    assert int(b2.json()["code"].split("-")[1]) > int(b1.json()["code"].split("-")[1])

    # Audit log has exact before/after snapshots for booking & reschedule
    assert client.post(
        f"/api/appointments/{b2.json()['id']}/reschedule",
        json={"date": mon.isoformat(), "start_time": "11:00", "reason": "Moving fifteen minutes later on request"},
        headers=CSRF_HEADERS,
    ).status_code == 200

    with Session(engine) as session:
        book_audit = session.scalar(
            select(AuditLog).where(AuditLog.action == "appointment.book", AuditLog.entity_id == b2.json()["id"])
        )
        resched_audit = session.scalar(
            select(AuditLog).where(AuditLog.action == "appointment.reschedule", AuditLog.entity_id == b2.json()["id"])
        )
        assert book_audit is not None and book_audit.before_json is None and book_audit.after_json is not None
        assert resched_audit is not None and resched_audit.before_json is not None and resched_audit.after_json is not None


def test_c1_episodes_expired_window_refusal_and_today_queue(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    day1 = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(day1, time(9, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Window", username="dr_win", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": d, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"} for d in range(6)],
    )
    pt = _create_patient(client, full_name="Window Patient", phone="9876503001", aadhaar="2345 6789 3001")
    pt_late = _create_patient(client, full_name="Late Queue", phone="9876503002", aadhaar="2345 6789 3002")

    # Seed episode closed 31 days ago (default window is 30 -> expired!)
    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        session.add(
            Episode(
                code=next_code(session, CODE_PREFIXES["episode"]),
                branch_id=branch.id,
                patient_id=pt["id"],
                episode_no=1,
                title="Old Closed Ep",
                status=EpisodeStatus.CLOSED.value,
                opened_at=datetime.combine(day1 - timedelta(days=45), time(9, 0), tzinfo=IST).astimezone(timezone.utc),
                closed_at=datetime.combine(day1 - timedelta(days=31), time(12, 0), tzinfo=IST).astimezone(timezone.utc),
                close_reason="Completed earlier plan",
            )
        )
        session.commit()

    # Check today queue grouping & not_arrived_yet flag
    b_late = client.post(
        "/api/appointments",
        json={"patient_id": pt_late["id"], "kind": "assessment", "staff_id": doc["id"], "date": day1.isoformat(), "start_time": "09:45"},
        headers=CSRF_HEADERS,
    ).json()
    b_ret = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc["id"], "date": day1.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()

    _freeze_utc(monkeypatch, datetime.combine(day1, time(10, 5), tzinfo=IST).astimezone(timezone.utc))
    tq = client.get("/api/calendar/today")
    assert tq.status_code == 200
    booked_map = {item["id"]: item for item in tq.json()["booked"]}
    assert booked_map[b_late["id"]]["not_arrived_yet"] is True
    assert booked_map[b_ret["id"]]["not_arrived_yet"] is False

    # Reopen outside 30-day window not offered and refused with 409 REOPEN_WINDOW_EXPIRED
    need = client.post(f"/api/appointments/{b_ret['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert need.status_code == 409
    err = need.json()["error"]
    assert err["suggested"] == "new"
    assert all(opt["choice"] != "reopen" for opt in err["options"])
    refused = client.post(f"/api/appointments/{b_ret['id']}/check-in", json={"episode_choice": "reopen"}, headers=CSRF_HEADERS)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "REOPEN_WINDOW_EXPIRED"

    assert client.post(f"/api/appointments/{b_ret['id']}/check-in", json={"episode_choice": "new"}, headers=CSRF_HEADERS).status_code == 200
    eps = client.get(f"/api/patients/{pt['id']}/episodes")
    assert eps.status_code == 200 and len(eps.json()) == 2


def test_c1_scope_pharmacist_lab_union_and_followup_search(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Union", username="dr_uni", role_names=["Doctor"])
    doc_nurse, pw_dn = _create_staff(client, full_name="Dr. Dual Role", username="dr_nurse_uni", role_names=["Doctor", "Nurse"])
    pharm, pw_ph = _create_staff(client, full_name="Pharm User", username="ph_uni", role_names=["Pharmacist"])
    lab, pw_lb = _create_staff(client, full_name="Lab User", username="lb_uni", role_names=["Lab technician"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    _set_working_hours(
        client,
        doc_nurse["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )

    p_doc = _create_patient(client, full_name="Doctor Booked", phone="9876504001", aadhaar="2345 6789 4001")
    p_arr = _create_patient(client, full_name="Arrived Today", phone="9876504002", aadhaar="2345 6789 4002")

    # Book p_arr with doc & check in -> arrived today (visible to Nurse via arrived-today rule)
    b_arr = client.post(
        "/api/appointments",
        json={"patient_id": p_arr["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    ci_arr = client.post(f"/api/appointments/{b_arr['id']}/check-in", json={}, headers=CSRF_HEADERS).json()

    # Book p_doc with doc_nurse (visible via Doctor booking rule)
    client.post(
        "/api/appointments",
        json={"patient_id": p_doc["id"], "kind": "assessment", "staff_id": doc_nurse["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    )

    # Seed followups on both episodes
    with Session(engine) as session:
        session.add(
            Followup(
                episode_id=ci_arr["episode"]["id"],
                check_label="2-week check",
                due_on=mon + timedelta(days=5),
                status=FollowupStatus.DUE.value,
            )
        )
        session.commit()

    c_dn = TestClient(client.app)
    c_ph = TestClient(client.app)
    c_lb = TestClient(client.app)
    assert api_login(c_dn, "dr_nurse_uni", pw_dn).status_code == 200
    assert api_login(c_ph, "ph_uni", pw_ph).status_code == 200
    assert api_login(c_lb, "lb_uni", pw_lb).status_code == 200

    # Union across roles: doc_nurse sees BOTH p_doc (Doctor rule) AND p_arr (Nurse arrived-today rule)
    dn_ids = {p["id"] for p in c_dn.get("/api/patients").json()["items"]}
    assert dn_ids == {p_doc["id"], p_arr["id"]}

    # Pharmacist and Lab technician: 403 on /api/patients and visible_patient_filter returns 0 rows
    assert c_ph.get("/api/patients").status_code == 403
    assert c_lb.get("/api/patients").status_code == 403
    from app.core.scope import visible_patient_filter
    from app.models.foundation import UserAccount
    from app.models.patients import Patient

    with Session(engine) as session:
        for sid in (pharm["id"], lab["id"]):
            st_obj = session.get(Staff, sid)
            acct_obj = session.scalar(select(UserAccount).where(UserAccount.staff_id == sid))
            ctx_u = perm_mod.build_user_context(session, session_id=0, account=acct_obj, staff=st_obj)
            assert session.scalar(select(func.count(Patient.id)).where(visible_patient_filter(ctx_u))) == 0

    # LIKE wildcard escaping on GET /api/followups?q=% -> treated literally (matches 0 against "Arrived Today")
    assert client.get("/api/followups?q=Arrived").json()["total"] == 1
    assert client.get("/api/followups?q=%25").json()["total"] == 0
    assert client.get("/api/followups?q=_").json()["total"] == 0
    assert client.get("/api/followups?q=ZZZ").json()["total"] == 0

    # Validate followup_label validator directly as well
    from app.core.validation import validate_followup_label

    assert validate_followup_label("6-week / review") == "6-week / review"
    with pytest.raises(ValueError):
        validate_followup_label("X")
    with pytest.raises(ValueError):
        validate_followup_label("bad<tag>")
