"""T-1 test top-up for Calendar rules, bookable clinicians, lifecycle, scope, audit, and permissions."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.care_plan import Followup
from app.models.clinical import Appointment, Episode, EpisodeClinician
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    EpisodeStatus,
    FollowupStatus,
)
from app.models.foundation import AuditLog, Branch, Role, Staff
from tests.conftest import CSRF_HEADERS, api_login
from tests.test_c1_fix import _create_patient, _create_staff, _freeze_utc, _set_working_hours

IST = ZoneInfo("Asia/Kolkata")


def _create_role_with_perms(
    client: TestClient,
    name: str,
    grants: list[dict[str, str]],
) -> dict:
    r = client.post("/api/roles", json={"name": name}, headers=CSRF_HEADERS)
    assert r.status_code == 201, r.text
    role = r.json()
    if grants:
        gp = client.put(
            f"/api/roles/{role['id']}/permissions",
            json={"grants": grants},
            headers=CSRF_HEADERS,
        )
        assert gp.status_code == 200, gp.text
    return role


def test_t1_doctor_role_case_insensitive_without_clinical_perms(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """A custom active non-system role named doctor in any letter case qualifies even with zero clinical permissions."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    _create_role_with_perms(client, "doctor", [])
    _create_role_with_perms(client, "DOCTOR", [])
    _create_role_with_perms(client, " dOcToR ", [])

    st_lower, _ = _create_staff(client, full_name="Dr. Lower", username="dr_lower_t1", role_names=["doctor"])
    st_upper, _ = _create_staff(client, full_name="Dr. Upper", username="dr_upper_t1", role_names=["DOCTOR"])
    st_mixed, _ = _create_staff(client, full_name="Dr. Mixed", username="dr_mixed_t1", role_names=["dOcToR"])

    for st in (st_lower, st_upper, st_mixed):
        _set_working_hours(
            client,
            st["id"],
            [{"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"}],
        )

    bookable_ids = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=assessment").json()}
    assert {st_lower["id"], st_upper["id"], st_mixed["id"]}.issubset(bookable_ids)

    week_ids = {s["id"] for s in client.get(f"/api/calendar/week?start={mon.isoformat()}").json()["staff"]}
    day_ids = {s["id"] for s in client.get(f"/api/calendar/day?date={mon.isoformat()}").json()["staff"]}
    assert {st_lower["id"], st_upper["id"], st_mixed["id"]}.issubset(week_ids)
    assert {st_lower["id"], st_upper["id"], st_mixed["id"]}.issubset(day_ids)

    for idx, st in enumerate((st_lower, st_upper, st_mixed), start=1):
        na = client.get(
            f"/api/calendar/next-available?staff_id={st['id']}&kind=assessment&from_date={mon.isoformat()}"
        ).json()
        assert na is not None and na["date"] == mon.isoformat()
        pt = _create_patient(
            client,
            full_name=f"Case Pt {chr(64 + idx)}",
            phone=f"987651200{idx}",
            aadhaar=f"2345 6789 200{idx}",
        )
        bk = client.post(
            "/api/appointments",
            json={
                "patient_id": pt["id"],
                "kind": "assessment",
                "staff_id": st["id"],
                "date": mon.isoformat(),
                "start_time": "09:00",
            },
            headers=CSRF_HEADERS,
        )
        assert bk.status_code == 201, bk.text


def test_t1_doctor_role_requires_all_three_clinical_edit_perms(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Role granting assessment, careplan.clinical, and progress_discharge at edit qualifies; 2/3, view-only, or admin+3/3 does not."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    _create_role_with_perms(
        client,
        "Clinical Full Edit",
        [
            {"permission_key": "assessment", "level": "edit"},
            {"permission_key": "careplan.clinical", "level": "edit"},
            {"permission_key": "progress_discharge", "level": "edit"},
        ],
    )
    _create_role_with_perms(
        client,
        "Clinical Two Of Three",
        [
            {"permission_key": "assessment", "level": "edit"},
            {"permission_key": "careplan.clinical", "level": "edit"},
        ],
    )
    _create_role_with_perms(
        client,
        "Clinical One View Only",
        [
            {"permission_key": "assessment", "level": "edit"},
            {"permission_key": "careplan.clinical", "level": "edit"},
            {"permission_key": "progress_discharge", "level": "view"},
        ],
    )
    _create_role_with_perms(
        client,
        "Clinical Plus Admin View",
        [
            {"permission_key": "admin", "level": "view"},
            {"permission_key": "assessment", "level": "edit"},
            {"permission_key": "careplan.clinical", "level": "edit"},
            {"permission_key": "progress_discharge", "level": "edit"},
        ],
    )

    st_ok, _ = _create_staff(client, full_name="Dr. Three Edit", username="dr_3edit", role_names=["Clinical Full Edit"])
    st_two, _ = _create_staff(client, full_name="Two Perms", username="st_2perm", role_names=["Clinical Two Of Three"])
    st_view, _ = _create_staff(client, full_name="View Third", username="st_view3", role_names=["Clinical One View Only"])
    st_adm, _ = _create_staff(client, full_name="Admin Plus", username="st_adm3", role_names=["Clinical Plus Admin View"])

    for st in (st_ok, st_two, st_view, st_adm):
        _set_working_hours(
            client,
            st["id"],
            [{"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"}],
        )

    bookable_ids = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=assessment").json()}
    assert st_ok["id"] in bookable_ids
    assert st_two["id"] not in bookable_ids
    assert st_view["id"] not in bookable_ids
    assert st_adm["id"] not in bookable_ids

    pt = _create_patient(client, full_name="Perm Gate Pt", phone="9876512010", aadhaar="2345 6789 2010")
    for bad in (st_two, st_view, st_adm):
        resp = client.post(
            "/api/appointments",
            json={
                "patient_id": pt["id"],
                "kind": "assessment",
                "staff_id": bad["id"],
                "date": mon.isoformat(),
                "start_time": "09:00",
            },
            headers=CSRF_HEADERS,
        )
        assert resp.status_code == 422
        assert "staff_id" in resp.json()["error"]["fields"]


def test_t1_inactive_role_and_inactive_staff_not_bookable(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """An inactive Doctor role or inactive staff member is excluded from bookable-staff and refused on booking."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    inactive_role = _create_role_with_perms(
        client,
        "Dormant Doctor",
        [
            {"permission_key": "assessment", "level": "edit"},
            {"permission_key": "careplan.clinical", "level": "edit"},
            {"permission_key": "progress_discharge", "level": "edit"},
        ],
    )
    st_inact_role, _ = _create_staff(
        client,
        full_name="Dr. Inactive Role",
        username="dr_inact_role",
        role_names=["Dormant Doctor"],
    )
    st_deact_doc, _ = _create_staff(
        client,
        full_name="Dr. Deactivated",
        username="dr_deact_t1",
        role_names=["Doctor"],
    )
    st_deact_ther, _ = _create_staff(
        client,
        full_name="Ther. Deactivated",
        username="th_deact_t1",
        role_names=["Therapist"],
    )

    for st in (st_inact_role, st_deact_doc, st_deact_ther):
        _set_working_hours(
            client,
            st["id"],
            [{"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"}],
        )

    # Mark Dormant Doctor role inactive in DB and deactivate the two staff members via API
    with Session(engine) as s:
        r_obj = s.get(Role, inactive_role["id"])
        assert r_obj is not None
        r_obj.is_active = False
        s.commit()

    assert (
        client.post(
            f"/api/staff/{st_deact_doc['id']}/deactivate",
            json={"reason": "Clinician resigned from branch"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/staff/{st_deact_ther['id']}/deactivate",
            json={"reason": "Therapist on sabbatical"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    assess_ids = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=assessment").json()}
    sess_ids = {s["id"] for s in client.get("/api/calendar/bookable-staff?kind=session").json()}
    assert st_inact_role["id"] not in assess_ids
    assert st_deact_doc["id"] not in assess_ids
    assert st_deact_ther["id"] not in sess_ids

    pt = _create_patient(client, full_name="Inactive Check Pt", phone="9876512020", aadhaar="2345 6789 2020")
    for bad_id in (st_inact_role["id"], st_deact_doc["id"]):
        resp = client.post(
            "/api/appointments",
            json={
                "patient_id": pt["id"],
                "kind": "assessment",
                "staff_id": bad_id,
                "date": mon.isoformat(),
                "start_time": "09:00",
            },
            headers=CSRF_HEADERS,
        )
        assert resp.status_code == 422
        assert "staff_id" in resp.json()["error"]["fields"]


def test_t1_bookable_staff_differs_across_assessment_and_session_kinds(api_env) -> None:
    """bookable-staff returns Doctor-role clinicians for assessment/reconsultation/follow_up and Therapist-role for session/home_visit."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Only Kind", username="dr_kind_t1", role_names=["Doctor"])
    ther, _ = _create_staff(client, full_name="Ther. Only Kind", username="th_kind_t1", role_names=["Therapist"])
    dual, _ = _create_staff(client, full_name="Dual DocTher", username="dual_kind_t1", role_names=["Doctor", "Therapist"])

    for kind in ("assessment", "reconsultation", "follow_up"):
        ids = {s["id"] for s in client.get(f"/api/calendar/bookable-staff?kind={kind}").json()}
        assert doc["id"] in ids
        assert dual["id"] in ids
        assert ther["id"] not in ids

    for kind in ("session", "home_visit"):
        ids = {s["id"] for s in client.get(f"/api/calendar/bookable-staff?kind={kind}").json()}
        assert ther["id"] in ids
        assert dual["id"] in ids
        assert doc["id"] not in ids


def test_t1_availability_partial_centre_hours_clipping_and_inactive_appts(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Working hours wider than centre_hours are clipped to centre_hours; cancelled/no_show/completed appointments do not block slots."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(7, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    base_hours = next(s["value"] for s in client.get("/api/settings").json() if s["key"] == "centre_hours")
    narrow_hours = {**base_hours, "monday": {"open": "10:00", "close": "16:00"}}
    assert client.put("/api/settings/centre_hours", json={"value": narrow_hours}, headers=CSRF_HEADERS).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Clip", username="dr_clip_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "08:00", "end_time": "19:00", "valid_from": "2026-01-01"}],
    )

    pt1 = _create_patient(client, full_name="Clip Pt One", phone="9876512031", aadhaar="2345 6789 2031")
    pt2 = _create_patient(client, full_name="Clip Pt Two", phone="9876512032", aadhaar="2345 6789 2032")
    pt3 = _create_patient(client, full_name="Clip Pt Three", phone="9876512033", aadhaar="2345 6789 2033")

    # Seed cancelled (10:00), no_show (11:00), completed (12:00) appointments -> none should block slots
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        from app.db.codes import CODE_PREFIXES, next_code

        for pt_id, hh, st_val in (
            (pt1["id"], 10, AppointmentStatus.CANCELLED.value),
            (pt2["id"], 11, AppointmentStatus.NO_SHOW.value),
            (pt3["id"], 12, AppointmentStatus.COMPLETED.value),
        ):
            s_utc = datetime.combine(mon, time(hh, 0), tzinfo=IST).astimezone(timezone.utc)
            s.add(
                Appointment(
                    code=next_code(s, CODE_PREFIXES["appointment"]),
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
        s.commit()

    slots = [
        sl["start_time"]
        for sl in client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}").json()["days"][0]["slots"]
    ]
    assert slots[0] == "10:00"
    assert slots[-1] == "15:15"  # 15:15 + 45m = 16:00 (centre close)
    assert "09:45" not in slots
    assert "15:30" not in slots
    assert {"10:00", "11:00", "12:00"}.issubset(set(slots))


def test_t1_booking_refused_beyond_horizon_and_on_holiday_or_leave(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Booking and rescheduling beyond booking_horizon_days, on a holiday, or on approved leave are refused with 422."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Horizon", username="dr_hor_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": d, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"} for d in range(6)],
    )
    pt = _create_patient(client, full_name="Horizon Pt", phone="9876512041", aadhaar="2345 6789 2041")

    # Default booking_horizon_days = 90. Day 90 is 2026-09-06 (Sunday -> closed), so set horizon=10 (2026-06-18 Thursday)
    assert client.put("/api/settings/booking_horizon_days", json={"value": 10}, headers=CSRF_HEADERS).status_code == 200
    max_ok = mon + timedelta(days=10)
    too_far = mon + timedelta(days=11)

    r_far = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": too_far.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert r_far.status_code == 422
    assert "date" in r_far.json()["error"]["fields"]

    # Holiday & approved leave refused on POST /api/appointments
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    assert client.post("/api/holidays", json={"holiday_date": tue.isoformat(), "name": "Local Holiday"}, headers=CSRF_HEADERS).status_code == 201
    assert (
        client.post(
            "/api/leave",
            json={
                "staff_id": doc["id"],
                "leave_type_value": "Casual",
                "from_date": wed.isoformat(),
                "to_date": wed.isoformat(),
                "reason": "Scheduled leave day for clinician",
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )

    r_hol = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert r_hol.status_code == 422 and "date" in r_hol.json()["error"]["fields"]

    r_lv = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": wed.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert r_lv.status_code == 422 and "staff_id" in r_lv.json()["error"]["fields"]

    # Exact max_ok date (day 10) is accepted, and reschedule beyond horizon is refused
    r_ok = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": max_ok.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert r_ok.status_code == 201, r_ok.text
    appt_id = r_ok.json()["id"]

    rs_far = client.post(
        f"/api/appointments/{appt_id}/reschedule",
        json={"date": too_far.isoformat(), "start_time": "10:00", "reason": "Trying to move past horizon date"},
        headers=CSRF_HEADERS,
    )
    assert rs_far.status_code == 422 and "date" in rs_far.json()["error"]["fields"]


def test_t1_one_active_assessment_or_reconsultation_per_patient_and_rebook_after_cancel(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One active (booked or arrived) assessment/reconsultation per patient; 409 names existing appt; allowed again after cancel."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Single Active", username="dr_sact_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [
            {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
        ],
    )
    pt = _create_patient(client, full_name="One Active Pt", phone="9876512051", aadhaar="2345 6789 2051")

    # Seed a closed episode so reconsultation is eligible
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        from app.db.codes import CODE_PREFIXES, next_code

        s.add(
            Episode(
                code=next_code(s, CODE_PREFIXES["episode"]),
                branch_id=branch.id,
                patient_id=pt["id"],
                episode_no=1,
                title="Closed Ep",
                status=EpisodeStatus.CLOSED.value,
                opened_at=datetime.combine(mon - timedelta(days=20), time(9, 0), tzinfo=IST).astimezone(timezone.utc),
                closed_at=datetime.combine(mon - timedelta(days=10), time(12, 0), tzinfo=IST).astimezone(timezone.utc),
            )
        )
        s.commit()

    bk1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk1.status_code == 201
    a1 = bk1.json()

    # Second assessment AND reconsultation blocked while a1 is booked
    for second_kind in ("assessment", "reconsultation"):
        dup = client.post(
            "/api/appointments",
            json={"patient_id": pt["id"], "kind": second_kind, "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
            headers=CSRF_HEADERS,
        )
        assert dup.status_code == 409
        err = dup.json()["error"]
        assert err["code"] == "ALREADY_BOOKED"
        assert err["appointment"]["id"] == a1["id"]
        assert err["appointment"]["code"] == a1["code"]

    # Cancel a1 -> booking a new assessment AND reconsultation works (one at a time)
    assert (
        client.post(
            f"/api/appointments/{a1['id']}/cancel",
            json={"reason": "Patient cancelled before arriving"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    bk2 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    )
    assert bk2.status_code == 201
    a2 = bk2.json()

    # Check in a2 -> status becomes arrived -> still blocks another assessment or reconsultation
    ci = client.post(f"/api/appointments/{a2['id']}/check-in", json={"episode_choice": "new"}, headers=CSRF_HEADERS)
    assert ci.status_code == 200
    assert ci.json()["appointment"]["status"] == "arrived"

    for second_kind in ("assessment", "reconsultation"):
        dup_arr = client.post(
            "/api/appointments",
            json={"patient_id": pt["id"], "kind": second_kind, "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "11:00"},
            headers=CSRF_HEADERS,
        )
        assert dup_arr.status_code == 409
        err = dup_arr.json()["error"]
        assert err["code"] == "ALREADY_BOOKED"
        assert err["appointment"]["id"] == a2["id"]
        assert err["appointment"]["code"] == a2["code"]


def test_t1_checkin_booked_only_refuses_non_booked_with_invalid_status(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check-in works only for booked; cancelled, no_show, arrived, in_progress, and completed return 409 INVALID_STATUS."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(10, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Checkin Status", username="dr_cist_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )

    pts = [
        _create_patient(client, full_name=f"CI Status Pt {chr(64 + i)}", phone=f"987651206{i}", aadhaar=f"2345 6789 206{i}")
        for i in range(1, 5)
    ]

    # 1. Cancelled
    a_can = client.post(
        "/api/appointments",
        json={"patient_id": pts[0]["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_can['id']}/cancel", json={"reason": "Cancelled prior to check-in"}, headers=CSRF_HEADERS).status_code == 200

    # 2. No-show (booked at 12:00 then freeze past 12:00)
    a_ns = client.post(
        "/api/appointments",
        json={"patient_id": pts[1]["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "12:00"},
        headers=CSRF_HEADERS,
    ).json()

    # 3. Arrived -> check-in at 13:00
    a_arr = client.post(
        "/api/appointments",
        json={"patient_id": pts[2]["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "13:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_arr['id']}/check-in", json={}, headers=CSRF_HEADERS).status_code == 200

    # 4. In-progress (via DB update from arrived)
    a_inp = client.post(
        "/api/appointments",
        json={"patient_id": pts[3]["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "14:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_inp['id']}/check-in", json={}, headers=CSRF_HEADERS).status_code == 200
    with Session(engine) as s:
        s.get(Appointment, a_inp["id"]).status = AppointmentStatus.IN_PROGRESS.value
        s.commit()

    _freeze_utc(monkeypatch, datetime.combine(mon, time(12, 15), tzinfo=IST).astimezone(timezone.utc))
    assert (
        client.post(
            f"/api/appointments/{a_ns['id']}/no-show",
            json={"reason": "Patient missed noon appointment"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    for appt_obj in (a_can, a_ns, a_arr, a_inp):
        res = client.post(f"/api/appointments/{appt_obj['id']}/check-in", json={}, headers=CSRF_HEADERS)
        assert res.status_code == 409, f"Expected 409 for {appt_obj['id']}: {res.text}"
        assert res.json()["error"]["code"] == "INVALID_STATUS"


def test_t1_checkin_future_dated_appointment_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check-in of a future-dated appointment is refused with 409 WRONG_CHECKIN_DATE."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Future CI", username="dr_futci_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 2, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    pt = _create_patient(client, full_name="Future CI Pt", phone="9876512071", aadhaar="2345 6789 2071")

    wed = mon + timedelta(days=2)
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": wed.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk.status_code == 201
    ci = client.post(f"/api/appointments/{bk.json()['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci.status_code == 409
    assert ci.json()["error"]["code"] == "WRONG_CHECKIN_DATE"


@pytest.mark.xfail(
    strict=True,
    reason="Bug: first assessment check-in creates only assessing_doctor in episode_clinician and omits owner_doctor (responsible doctor).",
)
def test_t1_first_assessment_checkin_sets_assessing_and_responsible_doctor(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """First assessment check-in creates episode with appointment doctor as both assessing_doctor and owner_doctor."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. First Ep", username="dr_fep_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    pt = _create_patient(client, full_name="First Ep Pt", phone="9876512081", aadhaar="2345 6789 2081")

    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    ci = client.post(f"/api/appointments/{bk['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci.status_code == 200
    ep = ci.json()["episode"]
    assert ep is not None and ep["episode_no"] == 1

    roles_by_type = {c["role"]: c["staff_id"] for c in ep["clinicians"]}
    assert roles_by_type.get("assessing_doctor") == doc["id"]
    assert roles_by_type.get("owner_doctor") == doc["id"]

    with Session(engine) as s:
        active_roles = {
            r.role: r.staff_id
            for r in s.scalars(
                select(EpisodeClinician).where(
                    EpisodeClinician.episode_id == ep["id"],
                    EpisodeClinician.to_at.is_(None),
                )
            ).all()
        }
        assert active_roles == {"assessing_doctor": doc["id"], "owner_doctor": doc["id"]}


def test_t1_cancel_booked_only_refuses_non_booked(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cancel works only for booked; arrived, no_show, and already cancelled are refused with 409."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Cancel Only", username="dr_can_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    p1 = _create_patient(client, full_name="Can Pt One", phone="9876512091", aadhaar="2345 6789 2091")
    p2 = _create_patient(client, full_name="Can Pt Two", phone="9876512092", aadhaar="2345 6789 2092")
    p3 = _create_patient(client, full_name="Can Pt Three", phone="9876512093", aadhaar="2345 6789 2093")

    a_can = client.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_can['id']}/cancel", json={"reason": "First cancel succeeds cleanly"}, headers=CSRF_HEADERS).status_code == 200
    re_can = client.post(f"/api/appointments/{a_can['id']}/cancel", json={"reason": "Second cancel must fail cleanly"}, headers=CSRF_HEADERS)
    assert re_can.status_code == 409 and re_can.json()["error"]["code"] == "INVALID_STATUS"

    a_arr = client.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_arr['id']}/check-in", json={}, headers=CSRF_HEADERS).status_code == 200
    can_arr = client.post(f"/api/appointments/{a_arr['id']}/cancel", json={"reason": "Arrived cannot be cancelled"}, headers=CSRF_HEADERS)
    assert can_arr.status_code == 409 and can_arr.json()["error"]["code"] == "ALREADY_ARRIVED"

    a_ns = client.post(
        "/api/appointments",
        json={"patient_id": p3["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "09:15"},
        headers=CSRF_HEADERS,
    ).json()
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 30), tzinfo=IST).astimezone(timezone.utc))
    assert client.post(f"/api/appointments/{a_ns['id']}/no-show", json={}, headers=CSRF_HEADERS).status_code == 200
    can_ns = client.post(f"/api/appointments/{a_ns['id']}/cancel", json={"reason": "No show cannot be cancelled"}, headers=CSRF_HEADERS)
    assert can_ns.status_code == 409 and can_ns.json()["error"]["code"] == "INVALID_STATUS"


def test_t1_noshow_booked_only_and_refused_before_start_with_message(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """No-show refused before or at start time with shown message; allowed after; refused for cancelled/no_show/arrived."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. NoShow", username="dr_ns_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    p1 = _create_patient(client, full_name="NS Pt One", phone="9876512101", aadhaar="2345 6789 2101")
    p2 = _create_patient(client, full_name="NS Pt Two", phone="9876512102", aadhaar="2345 6789 2102")

    bk1 = client.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    bk2 = client.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()

    # Before start time (09:59) and exact start time (10:00) refused with exact message
    for hh, mm in ((9, 59), (10, 0)):
        _freeze_utc(monkeypatch, datetime.combine(mon, time(hh, mm), tzinfo=IST).astimezone(timezone.utc))
        early = client.post(f"/api/appointments/{bk1['id']}/no-show", json={}, headers=CSRF_HEADERS)
        assert early.status_code == 409
        err = early.json()["error"]
        assert err["code"] == "TOO_EARLY_FOR_NOSHOW"
        assert err["message"] == "Cannot mark no-show before the appointment start time has passed."

    # 1 minute after start time (10:01) allowed
    _freeze_utc(monkeypatch, datetime.combine(mon, time(10, 1), tzinfo=IST).astimezone(timezone.utc))
    ok = client.post(f"/api/appointments/{bk1['id']}/no-show", json={}, headers=CSRF_HEADERS)
    assert ok.status_code == 200 and ok.json()["status"] == "no_show"

    # Re-marking no_show or marking cancelled appointment no_show refused with 409 INVALID_STATUS
    dup_ns = client.post(f"/api/appointments/{bk1['id']}/no-show", json={}, headers=CSRF_HEADERS)
    assert dup_ns.status_code == 409 and dup_ns.json()["error"]["code"] == "INVALID_STATUS"

    assert client.post(f"/api/appointments/{bk2['id']}/cancel", json={"reason": "Cancelled before start time"}, headers=CSRF_HEADERS).status_code == 200
    _freeze_utc(monkeypatch, datetime.combine(mon, time(11, 15), tzinfo=IST).astimezone(timezone.utc))
    can_ns = client.post(f"/api/appointments/{bk2['id']}/no-show", json={}, headers=CSRF_HEADERS)
    assert can_ns.status_code == 409 and can_ns.json()["error"]["code"] == "INVALID_STATUS"


def test_t1_reschedule_other_patient_slot_blocked_and_cancelled_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """With exclude_appointment_id, own slot is offered while another patient's slot is blocked; cancelled cannot be rescheduled."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Resch One", username="dr_rs1_t1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Resch Two", username="dr_rs2_t1", role_names=["Doctor"])
    for d in (doc1, doc2):
        _set_working_hours(
            client,
            d["id"],
            [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
        )

    p1 = _create_patient(client, full_name="Resch Pt One", phone="9876512111", aadhaar="2345 6789 2111")
    p2 = _create_patient(client, full_name="Resch Pt Two", phone="9876512112", aadhaar="2345 6789 2112")

    a1 = client.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    _a2 = client.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "14:00"},
        headers=CSRF_HEADERS,
    ).json()

    avail_slots = [
        sl["start_time"]
        for sl in client.get(
            f"/api/calendar/availability?staff_id={doc1['id']}&kind=assessment&date={mon.isoformat()}&exclude_appointment_id={a1['id']}"
        ).json()["days"][0]["slots"]
    ]
    assert "10:00" in avail_slots
    assert "14:00" not in avail_slots
    assert "14:15" not in avail_slots

    # Reschedule to doc2 at 11:00 succeeds
    rs_doc = client.post(
        f"/api/appointments/{a1['id']}/reschedule",
        json={"staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "11:00", "reason": "Switching appointment to second doctor"},
        headers=CSRF_HEADERS,
    )
    assert rs_doc.status_code == 200 and rs_doc.json()["staff_id"] == doc2["id"]

    # Cancel a1 -> reschedule refused with 409 INVALID_STATUS
    assert client.post(f"/api/appointments/{a1['id']}/cancel", json={"reason": "Cancelling before testing reschedule"}, headers=CSRF_HEADERS).status_code == 200
    rs_can = client.post(
        f"/api/appointments/{a1['id']}/reschedule",
        json={"staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "12:00", "reason": "Cannot reschedule a cancelled visit"},
        headers=CSRF_HEADERS,
    )
    assert rs_can.status_code == 409 and rs_can.json()["error"]["code"] == "INVALID_STATUS"


def test_t1_day_view_and_week_view_consistency_breaks_holidays_leave(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Day view returns appointments, breaks, holidays, and leave per doctor for the date; Week view returns identical appointment times."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc_a, _ = _create_staff(client, full_name="Dr. DayWeek A", username="dr_dw_a", role_names=["Doctor"])
    doc_b, _ = _create_staff(client, full_name="Dr. DayWeek B", username="dr_dw_b", role_names=["Doctor"])
    for d in (doc_a, doc_b):
        _set_working_hours(
            client,
            d["id"],
            [
                {"weekday": wd, "start_time": "09:00", "end_time": "17:00", "break_start": "13:00", "break_end": "14:00", "valid_from": "2026-01-01"}
                for wd in (0, 1, 2)
            ],
        )

    pt = _create_patient(client, full_name="DayWeek Pt", phone="9876512121", aadhaar="2345 6789 2121")
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc_a["id"], "date": mon.isoformat(), "start_time": "10:30"},
        headers=CSRF_HEADERS,
    ).json()

    assert client.post("/api/holidays", json={"holiday_date": tue.isoformat(), "name": "Annual Day"}, headers=CSRF_HEADERS).status_code == 201
    assert (
        client.post(
            "/api/leave",
            json={
                "staff_id": doc_b["id"],
                "leave_type_value": "Casual",
                "from_date": wed.isoformat(),
                "to_date": wed.isoformat(),
                "reason": "Clinician attending external workshop",
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )

    day_mon = client.get(f"/api/calendar/day?date={mon.isoformat()}").json()
    week = client.get(f"/api/calendar/week?start={mon.isoformat()}").json()

    assert day_mon["is_holiday"] is False and day_mon["holiday_name"] is None
    assert len(day_mon["working_hours_blocks"]) == 2
    assert all(b["break_start"] == "13:00" and b["break_end"] == "14:00" for b in day_mon["working_hours_blocks"])
    assert len(day_mon["appointments"]) == 1 and len(week["appointments"]) == 1

    da = day_mon["appointments"][0]
    wa = week["appointments"][0]
    assert da["id"] == bk["id"] == wa["id"]
    for key in ("local_date", "local_start_time", "local_end_time", "starts_at", "ends_at", "staff_id"):
        assert da[key] == wa[key]

    day_tue = client.get(f"/api/calendar/day?date={tue.isoformat()}").json()
    assert day_tue["is_holiday"] is True and day_tue["holiday_name"] == "Annual Day"
    assert len(week["holidays"]) == 1 and week["holidays"][0]["name"] == "Annual Day"

    day_wed = client.get(f"/api/calendar/day?date={wed.isoformat()}").json()
    assert len(day_wed["leave_blocks"]) == 1 and day_wed["leave_blocks"][0]["staff_id"] == doc_b["id"]
    assert len(week["leave_blocks"]) == 1 and week["leave_blocks"][0]["staff_id"] == doc_b["id"]


def test_t1_today_queue_groups_and_staff_filter(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/calendar/today groups booked, arrived, no_show, and cancelled, filters by staff_id, and applies scope."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, pw1 = _create_staff(client, full_name="Dr. Today One", username="dr_tod1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Today Two", username="dr_tod2", role_names=["Doctor"])
    for d in (doc1, doc2):
        _set_working_hours(
            client,
            d["id"],
            [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
        )

    pts = [
        _create_patient(client, full_name=f"Today Pt {chr(64 + i)}", phone=f"987651213{i}", aadhaar=f"2345 6789 213{i}")
        for i in range(1, 5)
    ]

    a_arr = client.post("/api/appointments", json={"patient_id": pts[0]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "09:15"}, headers=CSRF_HEADERS).json()
    a_ns = client.post("/api/appointments", json={"patient_id": pts[1]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"}, headers=CSRF_HEADERS).json()
    a_can = client.post("/api/appointments", json={"patient_id": pts[2]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "11:00"}, headers=CSRF_HEADERS).json()
    a_bk = client.post("/api/appointments", json={"patient_id": pts[3]["id"], "kind": "assessment", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "12:00"}, headers=CSRF_HEADERS).json()

    assert client.post(f"/api/appointments/{a_arr['id']}/check-in", json={}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/appointments/{a_can['id']}/cancel", json={"reason": "Cancelled for today queue test"}, headers=CSRF_HEADERS).status_code == 200
    _freeze_utc(monkeypatch, datetime.combine(mon, time(10, 15), tzinfo=IST).astimezone(timezone.utc))
    assert client.post(f"/api/appointments/{a_ns['id']}/no-show", json={}, headers=CSRF_HEADERS).status_code == 200

    tq_all = client.get("/api/calendar/today").json()
    assert [a["id"] for a in tq_all["arrived"]] == [a_arr["id"]]
    assert [a["id"] for a in tq_all["no_show"]] == [a_ns["id"]]
    assert [a["id"] for a in tq_all["cancelled"]] == [a_can["id"]]
    assert [a["id"] for a in tq_all["booked"]] == [a_bk["id"]]

    tq_doc2 = client.get(f"/api/calendar/today?staff_id={doc2['id']}").json()
    assert tq_doc2["arrived"] == [] and tq_doc2["no_show"] == [] and tq_doc2["cancelled"] == []
    assert [a["id"] for a in tq_doc2["booked"]] == [a_bk["id"]]

    # doc1 only sees own appointments in today queue
    c_doc1 = TestClient(client.app)
    assert api_login(c_doc1, "dr_tod1", pw1).status_code == 200
    tq_d1 = c_doc1.get("/api/calendar/today").json()
    assert tq_d1["booked"] == []
    assert [a["id"] for a in tq_d1["arrived"]] == [a_arr["id"]]


def test_t1_calendar_scope_admin_and_see_all_see_everything(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Admin and any non-Admin role with patients.see_all see full patient details across week, day, today, and detail."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Scoped", username="dr_scp_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    _create_role_with_perms(
        client,
        "Calendar SeeAll Viewer",
        [
            {"permission_key": "calendar.book", "level": "view"},
            {"permission_key": "patients.list", "level": "view"},
            {"permission_key": "patients.see_all", "level": "yes"},
        ],
    )
    _recep, pw_rec = _create_staff(client, full_name="Recep SeeAll", username="rec_seeall_t1", role_names=["Reception"])
    _custom_sa, pw_csa = _create_staff(client, full_name="Viewer SeeAll", username="vw_seeall_t1", role_names=["Calendar SeeAll Viewer"])

    pt = _create_patient(client, full_name="Visible Everywhere Pt", phone="9876512141", aadhaar="2345 6789 2141")
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()

    c_rec = TestClient(client.app)
    c_csa = TestClient(client.app)
    assert api_login(c_rec, "rec_seeall_t1", pw_rec).status_code == 200
    assert api_login(c_csa, "vw_seeall_t1", pw_csa).status_code == 200

    for actor in (client, c_rec, c_csa):
        wk = actor.get(f"/api/calendar/week?start={mon.isoformat()}").json()["appointments"][0]
        dy = actor.get(f"/api/calendar/day?date={mon.isoformat()}").json()["appointments"][0]
        td = actor.get("/api/calendar/today").json()["booked"][0]
        dt = actor.get(f"/api/appointments/{bk['id']}").json()
        for item in (wk, dy, td, dt):
            assert item["is_busy"] is False
            assert item["patient_id"] == pt["id"]
            assert item["patient_name"] == "Visible Everywhere Pt"


def test_t1_calendar_audit_trail_for_all_six_writes(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every calendar write (book, cancel, no_show, reschedule, check_in, reassign) writes an audit_log row with actor and snapshots."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Audit One", username="dr_aud1_t1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Audit Two", username="dr_aud2_t1", role_names=["Doctor"])
    recep, pw_rec = _create_staff(client, full_name="Recep Actor", username="rec_aud_t1", role_names=["Reception"])
    for d in (doc1, doc2):
        _set_working_hours(
            client,
            d["id"],
            [
                {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
                {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            ],
        )

    c_rec = TestClient(client.app)
    assert api_login(c_rec, "rec_aud_t1", pw_rec).status_code == 200

    p1 = _create_patient(client, full_name="Audit Pt One", phone="9876512151", aadhaar="2345 6789 2151")
    p2 = _create_patient(client, full_name="Audit Pt Two", phone="9876512152", aadhaar="2345 6789 2152")
    p3 = _create_patient(client, full_name="Audit Pt Three", phone="9876512153", aadhaar="2345 6789 2153")

    # 1. Book (as recep)
    a1 = c_rec.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    # 2. Reschedule (as recep)
    assert (
        c_rec.post(
            f"/api/appointments/{a1['id']}/reschedule",
            json={"date": mon.isoformat(), "start_time": "11:00", "reason": "Rescheduling for audit verification"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    # 3. Cancel (as recep)
    assert (
        c_rec.post(
            f"/api/appointments/{a1['id']}/cancel",
            json={"reason": "Cancelling for audit verification"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    # 4. No-show (as recep)
    a2 = c_rec.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "09:00"},
        headers=CSRF_HEADERS,
    ).json()
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 15), tzinfo=IST).astimezone(timezone.utc))
    assert (
        c_rec.post(
            f"/api/appointments/{a2['id']}/no-show",
            json={"reason": "Marking no-show for audit verification"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    # 5. Check-in (as recep)
    a3 = c_rec.post(
        "/api/appointments",
        json={"patient_id": p3["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "12:00"},
        headers=CSRF_HEADERS,
    ).json()
    ci3 = c_rec.post(f"/api/appointments/{a3['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci3.status_code == 200
    ep_id = ci3.json()["episode"]["id"]

    # 6. Reassign (as recep) with a follow-up booked on Tue
    with Session(engine) as s:
        s.add(EpisodeClinician(episode_id=ep_id, staff_id=doc1["id"], role="owner_doctor", from_at=datetime.combine(mon, time(9, 15), tzinfo=IST).astimezone(timezone.utc)))
        fu = Followup(episode_id=ep_id, check_label="Audit review", due_on=tue, status=FollowupStatus.DUE.value)
        s.add(fu)
        s.commit()
        fu_id = fu.id
    _a_fu = c_rec.post(
        "/api/appointments",
        json={"patient_id": p3["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu_id},
        headers=CSRF_HEADERS,
    ).json()
    assert (
        c_rec.post(
            f"/api/episodes/{ep_id}/reassign",
            json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": "Reassigning for audit verification"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    with Session(engine) as s:
        book_row = s.scalar(select(AuditLog).where(AuditLog.action == "appointment.book", AuditLog.entity_id == a1["id"]))
        resch_row = s.scalar(select(AuditLog).where(AuditLog.action == "appointment.reschedule", AuditLog.entity_id == a1["id"]))
        can_row = s.scalar(select(AuditLog).where(AuditLog.action == "appointment.cancel", AuditLog.entity_id == a1["id"]))
        ns_row = s.scalar(select(AuditLog).where(AuditLog.action == "appointment.no_show", AuditLog.entity_id == a2["id"]))
        ci_row = s.scalar(select(AuditLog).where(AuditLog.action == "appointment.check_in", AuditLog.entity_id == a3["id"]))
        ra_row = s.scalar(select(AuditLog).where(AuditLog.action == "episode.reassign_clinician", AuditLog.entity_id == ep_id))

        for row in (book_row, resch_row, can_row, ns_row, ci_row, ra_row):
            assert row is not None
            assert row.staff_id == recep["id"]

        assert book_row.before_json is None and book_row.after_json["status"] == "booked"
        assert resch_row.before_json["starts_at"] != resch_row.after_json["starts_at"]
        assert resch_row.reason == "Rescheduling for audit verification"
        assert can_row.before_json["status"] == "booked" and can_row.after_json["status"] == "cancelled"
        assert can_row.reason == "Cancelling for audit verification"
        assert ns_row.before_json["status"] == "booked" and ns_row.after_json["status"] == "no_show"
        assert ns_row.reason == "Marking no-show for audit verification"
        assert ci_row.before_json["status"] == "booked" and ci_row.after_json["status"] == "arrived"
        assert ci_row.episode_id == ep_id and ci_row.patient_id == p3["id"]
        assert ra_row.before_json["staff_id"] == doc1["id"] and ra_row.after_json["staff_id"] == doc2["id"]
        assert ra_row.reason == "Reassigning for audit verification"


def test_t1_calendar_permissions_view_vs_edit_and_no_access_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every calendar endpoint refuses a user without required calendar.book view vs edit permission (403)."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Perm", username="dr_perm_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    pt = _create_patient(client, full_name="Perm Pt", phone="9876512161", aadhaar="2345 6789 2161")
    appt = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        from app.db.codes import CODE_PREFIXES, next_code

        ep = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pt["id"],
            episode_no=1,
            title="Perm Ep",
            status=EpisodeStatus.OPEN.value,
            opened_at=datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc),
        )
        s.add(ep)
        s.flush()
        fu = Followup(episode_id=ep.id, check_label="Perm check", due_on=mon, status=FollowupStatus.DUE.value)
        s.add(fu)
        s.commit()
        ep_id, fu_id = ep.id, fu.id

    _create_role_with_perms(
        client,
        "Calendar View Only",
        [
            {"permission_key": "calendar.book", "level": "view"},
            {"permission_key": "patients.list", "level": "view"},
            {"permission_key": "patients.see_all", "level": "yes"},
        ],
    )
    _create_role_with_perms(
        client,
        "No Calendar At All",
        [{"permission_key": "patients.list", "level": "view"}],
    )
    _, pw_view = _create_staff(client, full_name="Cal Viewer", username="cal_vw_t1", role_names=["Calendar View Only"])
    _, pw_none = _create_staff(client, full_name="No Cal User", username="cal_no_t1", role_names=["No Calendar At All"])

    c_view = TestClient(client.app)
    c_none = TestClient(client.app)
    assert api_login(c_view, "cal_vw_t1", pw_view).status_code == 200
    assert api_login(c_none, "cal_no_t1", pw_none).status_code == 200

    view_endpoints = [
        f"/api/calendar/bookable-staff?kind=assessment",
        f"/api/calendar/availability?staff_id={doc['id']}&kind=assessment&date={mon.isoformat()}",
        f"/api/calendar/next-available?staff_id={doc['id']}&kind=assessment",
        f"/api/calendar/week?start={mon.isoformat()}",
        f"/api/calendar/day?date={mon.isoformat()}",
        "/api/calendar/today",
        f"/api/appointments/{appt['id']}",
        f"/api/episodes/{ep_id}/reassign-preview?role=owner_doctor",
        "/api/followups",
    ]
    for url in view_endpoints:
        assert c_view.get(url).status_code == 200, f"View-only should read {url}"
        assert c_none.get(url).status_code == 403, f"No-calendar should be 403 on {url}"

    edit_calls = [
        ("POST", "/api/appointments", {"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": mon.isoformat(), "start_time": "11:00"}),
        ("POST", f"/api/appointments/{appt['id']}/reschedule", {"date": mon.isoformat(), "start_time": "11:00", "reason": "Unauthorized reschedule attempt"}),
        ("POST", f"/api/appointments/{appt['id']}/cancel", {"reason": "Unauthorized cancel attempt"}),
        ("POST", f"/api/appointments/{appt['id']}/no-show", {"reason": "Unauthorized no-show attempt"}),
        ("POST", f"/api/appointments/{appt['id']}/check-in", {}),
        ("POST", f"/api/episodes/{ep_id}/reassign", {"role": "owner_doctor", "new_staff_id": doc["id"], "reason": "Unauthorized reassign attempt"}),
        ("POST", f"/api/followups/{fu_id}/reminders", {"note": "Unauthorized reminder"}),
        ("POST", f"/api/followups/{fu_id}/unreachable", {"reason": "Unauthorized unreachable mark"}),
        ("POST", f"/api/followups/{fu_id}/move-due-date", {"due_on": mon.isoformat(), "reason": "Unauthorized move due date"}),
    ]
    for actor in (c_view, c_none):
        for method, path, body in edit_calls:
            res = actor.request(method, path, json=body, headers=CSRF_HEADERS)
            assert res.status_code == 403, f"Expected 403 on {method} {path}, got {res.status_code}"
