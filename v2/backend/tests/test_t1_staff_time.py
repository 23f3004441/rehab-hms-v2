"""T-1 test top-up for Staff time and pay: lunch breaks, copy shifts, leave, working hours overlaps, and HR permissions."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.clinical import Appointment
from app.models.enums import LeaveRequestStatus
from app.models.foundation import Branch
from app.models.staff_ops import LeaveRequest, WorkingHours
from tests.conftest import CSRF_HEADERS, api_login
from tests.test_c1_fix import _create_patient, _create_staff, _freeze_utc, _set_working_hours

IST = ZoneInfo("Asia/Kolkata")


def test_t1_working_hours_lunch_break_db_check_constraints_and_api_bounds(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both DB CHECK constraints (break_both_or_neither and break_inside_shift) and API break bounds reject invalid breaks."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Break Check", username="dr_brk_t1", role_names=["Doctor"])

    # 1. Database-level CHECK constraints: break_both_or_neither AND break_inside_shift
    db_invalid_breaks = [
        (time(13, 0), None),        # break_both_or_neither: start without end
        (None, time(14, 0)),        # break_both_or_neither: end without start
        (time(9, 0), time(10, 0)),  # break_inside_shift: break_start == start_time
        (time(8, 30), time(10, 0)), # break_inside_shift: break_start < start_time
        (time(16, 0), time(17, 0)), # break_inside_shift: break_end == end_time
        (time(16, 0), time(17, 30)),# break_inside_shift: break_end > end_time
        (time(13, 0), time(13, 0)), # break_inside_shift: break_end == break_start
        (time(14, 0), time(13, 0)), # break_inside_shift: break_end < break_start
    ]
    with Session(engine) as s:
        branch_id = s.scalar(select(Branch.id).limit(1))
        assert branch_id is not None
        for idx, (bs, be) in enumerate(db_invalid_breaks):
            s.add(
                WorkingHours(
                    staff_id=doc["id"],
                    branch_id=branch_id,
                    weekday=idx % 7,
                    start_time=time(9, 0),
                    end_time=time(17, 0),
                    break_start=bs,
                    break_end=be,
                    valid_from=date(2026, 1, 1),
                )
            )
            with pytest.raises(IntegrityError):
                s.commit()
            s.rollback()

    # 2. API bounds outside shift / equal start-end
    api_invalid = [
        ({"break_start": "08:30", "break_end": "10:00"}, "rows.0.break_start"),
        ({"break_start": "16:00", "break_end": "17:30"}, "rows.0.break_end"),
        ({"break_start": "13:00", "break_end": "13:00"}, "rows.0.break_end"),
    ]
    for brk, expected_field in api_invalid:
        res = client.put(
            f"/api/staff/{doc['id']}/working-hours",
            json={"rows": [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01", **brk}]},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422
        assert expected_field in res.json()["error"]["fields"]

    # 3. Valid break excludes overlapping 20-min follow_up slots (12:45..13:05 excluded; 12:30..12:50 included)
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "break_start": "13:00", "break_end": "14:00", "valid_from": "2026-01-01"}],
    )
    fu_slots = [
        sl["start_time"]
        for sl in client.get(f"/api/calendar/availability?staff_id={doc['id']}&kind=follow_up&date={mon.isoformat()}").json()["days"][0]["slots"]
    ]
    assert "12:30" in fu_slots
    assert "12:45" not in fu_slots
    assert "13:00" not in fu_slots
    assert "13:45" not in fu_slots
    assert "14:00" in fu_slots


def test_t1_copy_shifts_replace_and_add_never_duplicate_and_carry_breaks(api_env) -> None:
    """Copy shifts in replace/add never duplicates rows, preserves break fields, supports same-day split-shift add, and validates targets."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    doc_src, _ = _create_staff(client, full_name="Dr. Copy Src", username="dr_cps_t1", role_names=["Doctor"])
    doc_tgt, _ = _create_staff(client, full_name="Dr. Copy Tgt", username="dr_cpt_t1", role_names=["Doctor"])
    doc_empty, _ = _create_staff(client, full_name="Dr. Copy Empty", username="dr_cpe_t1", role_names=["Doctor"])

    # Copying from staff with zero shifts refused (422)
    r_empty = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_empty["id"], "to_staff_ids": [doc_tgt["id"]], "mode": "replace"},
        headers=CSRF_HEADERS,
    )
    assert r_empty.status_code == 422 and "from_staff_id" in r_empty.json()["error"]["fields"]

    # Duplicate target IDs refused (422)
    _set_working_hours(
        client,
        doc_src["id"],
        [{"weekday": 0, "start_time": "14:00", "end_time": "18:00", "break_start": "16:00", "break_end": "16:15", "valid_from": "2026-01-01"}],
    )
    r_dup_tgt = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_tgt["id"], doc_tgt["id"]], "mode": "replace"},
        headers=CSRF_HEADERS,
    )
    assert r_dup_tgt.status_code == 422 and "to_staff_ids" in r_dup_tgt.json()["error"]["fields"]

    # Replace mode twice never duplicates and preserves break_start/break_end
    for _ in range(2):
        r_rep = client.post(
            "/api/hr/working-hours/copy",
            json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_tgt["id"]], "mode": "replace"},
            headers=CSRF_HEADERS,
        )
        assert r_rep.status_code == 200
        rows = client.get(f"/api/staff/{doc_tgt['id']}/working-hours").json()
        assert len(rows) == 1
        assert rows[0]["break_start"] == "16:00" and rows[0]["break_end"] == "16:15"

    # Add mode on same weekday (Monday): target has 09:00-12:00 -> adding 14:00-18:00 succeeds with 2 rows (no duplicates)
    _set_working_hours(
        client,
        doc_tgt["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"}],
    )
    r_add_ok = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_tgt["id"]], "mode": "add"},
        headers=CSRF_HEADERS,
    )
    assert r_add_ok.status_code == 200
    rows_after = client.get(f"/api/staff/{doc_tgt['id']}/working-hours").json()
    assert len(rows_after) == 2
    assert [(r["start_time"], r["end_time"], r["break_start"], r["break_end"]) for r in rows_after] == [
        ("09:00", "12:00", None, None),
        ("14:00", "18:00", "16:00", "16:15"),
    ]

    # Running add again refuses overlap (422) rather than duplicating
    r_add_dup = client.post(
        "/api/hr/working-hours/copy",
        json={"from_staff_id": doc_src["id"], "to_staff_ids": [doc_tgt["id"]], "mode": "add"},
        headers=CSRF_HEADERS,
    )
    assert r_add_dup.status_code == 422
    assert len(client.get(f"/api/staff/{doc_tgt['id']}/working-hours").json()) == 2


def test_t1_leave_approved_blocks_rejected_and_cancelled_do_not(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Approved leave blocks that doctor's slots; cancelled, rejected, and requested leave do not; other doctor's slots stay open."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    thu = mon + timedelta(days=3)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Leave One", username="dr_lv1_t1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Leave Two", username="dr_lv2_t1", role_names=["Doctor"])
    for d in (doc1, doc2):
        _set_working_hours(
            client,
            d["id"],
            [{"weekday": wd, "start_time": "09:00", "end_time": "13:00", "valid_from": "2026-01-01"} for wd in (0, 1, 2, 3)],
        )
    pt = _create_patient(client, full_name="Leave Check Pt", phone="9876516001", aadhaar="2345 6789 6001")

    # Approved leave on Tuesday for doc1 -> blocks doc1 Tuesday slots, leaves doc2 Tuesday open
    lv = client.post(
        "/api/leave",
        json={
            "staff_id": doc1["id"],
            "leave_type_value": "Casual",
            "from_date": tue.isoformat(),
            "to_date": tue.isoformat(),
            "reason": "Doctor on approved leave Tuesday",
        },
        headers=CSRF_HEADERS,
    )
    assert lv.status_code == 201
    lv_id = lv.json()["leave"]["id"]

    assert client.get(f"/api/calendar/availability?staff_id={doc1['id']}&kind=assessment&date={tue.isoformat()}").json()["days"][0]["slots"] == []
    assert len(client.get(f"/api/calendar/availability?staff_id={doc2['id']}&kind=assessment&date={tue.isoformat()}").json()["days"][0]["slots"]) > 0

    # Cancel leave -> Tuesday slots restored and booking succeeds
    can_res = client.post(
        f"/api/leave/{lv_id}/cancel",
        json={"reason": "Doctor cancelled leave and returned"},
        headers=CSRF_HEADERS,
    )
    assert can_res.status_code == 200 and can_res.json()["status"] == "cancelled"
    assert len(client.get(f"/api/calendar/availability?staff_id={doc1['id']}&kind=assessment&date={tue.isoformat()}").json()["days"][0]["slots"]) > 0
    bk_tue = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk_tue.status_code == 201

    # Seed rejected (Wed) and requested (Thu) leave rows in DB -> neither blocks slots
    with Session(engine) as s:
        s.add(
            LeaveRequest(
                staff_id=doc1["id"],
                leave_type_value="Casual",
                from_date=wed,
                to_date=wed,
                status=LeaveRequestStatus.REJECTED.value,
                reason="Rejected leave request",
            )
        )
        s.add(
            LeaveRequest(
                staff_id=doc1["id"],
                leave_type_value="Casual",
                from_date=thu,
                to_date=thu,
                status=LeaveRequestStatus.REQUESTED.value,
                reason="Pending leave request",
            )
        )
        s.commit()

    assert len(client.get(f"/api/calendar/availability?staff_id={doc1['id']}&kind=assessment&date={wed.isoformat()}").json()["days"][0]["slots"]) > 0
    assert len(client.get(f"/api/calendar/availability?staff_id={doc1['id']}&kind=assessment&date={thu.isoformat()}").json()["days"][0]["slots"]) > 0


def test_t1_leave_touching_booked_appointments_reports_clash_without_cancelling(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Approved leave touching booked appointments succeeds, reports clashes, ignores cancelled ones, and keeps booked status."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Clash Leave", username="dr_clv_t1", role_names=["Doctor"])
    _set_working_hours(
        client,
        doc["id"],
        [{"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    p1 = _create_patient(client, full_name="Clash Leave Pt One", phone="9876516101", aadhaar="2345 6789 6101")
    p2 = _create_patient(client, full_name="Clash Leave Pt Two", phone="9876516102", aadhaar="2345 6789 6102")

    a_booked = client.post(
        "/api/appointments",
        json={"patient_id": p1["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).json()
    a_cancelled = client.post(
        "/api/appointments",
        json={"patient_id": p2["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert client.post(f"/api/appointments/{a_cancelled['id']}/cancel", json={"reason": "Cancelled prior to leave entry"}, headers=CSRF_HEADERS).status_code == 200

    lv = client.post(
        "/api/leave",
        json={
            "staff_id": doc["id"],
            "leave_type_value": "Sick",
            "from_date": tue.isoformat(),
            "to_date": tue.isoformat(),
            "reason": "Doctor unwell with viral fever",
        },
        headers=CSRF_HEADERS,
    )
    assert lv.status_code == 201
    clashes = lv.json()["clashing_appointments"]
    assert len(clashes) == 1
    assert clashes[0]["appointment_id"] == a_booked["id"]
    assert clashes[0]["code"] == a_booked["code"]

    # Existing booked appointment remains booked (not cancelled automatically)
    with Session(engine) as s:
        row = s.get(Appointment, a_booked["id"])
        assert row is not None and row.status == "booked"


def test_t1_working_hours_same_day_overlap_refused_and_split_or_non_overlapping_dates_allowed(api_env) -> None:
    """Overlapping shifts in same weekday+validity window are refused (422); boundary-touching split shifts and disjoint date ranges succeed."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. Overlap", username="dr_ovl_t1", role_names=["Doctor"])

    # Overlapping in same weekday and validity window -> 422
    bad_overlap = client.put(
        f"/api/staff/{doc['id']}/working-hours",
        json={
            "rows": [
                {"weekday": 0, "start_time": "09:00", "end_time": "13:00", "valid_from": "2026-01-01"},
                {"weekday": 0, "start_time": "12:30", "end_time": "17:00", "valid_from": "2026-01-01"},
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert bad_overlap.status_code == 422 and "rows.1" in bad_overlap.json()["error"]["fields"]

    # Boundary-touching split shifts (09:00-12:00 and 12:00-17:00) AND disjoint validity dates (Jan-Mar vs Apr-Jun) -> 200
    ok_split = client.put(
        f"/api/staff/{doc['id']}/working-hours",
        json={
            "rows": [
                {"weekday": 0, "start_time": "09:00", "end_time": "12:00", "valid_from": "2026-01-01"},
                {"weekday": 0, "start_time": "12:00", "end_time": "17:00", "valid_from": "2026-01-01"},
                {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01", "valid_to": "2026-03-31"},
                {"weekday": 1, "start_time": "10:00", "end_time": "18:00", "valid_from": "2026-04-01", "valid_to": "2026-06-30"},
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert ok_split.status_code == 200 and len(ok_split.json()["rows"]) == 4


def test_t1_hr_working_hours_and_leave_permissions_view_vs_edit(api_env) -> None:
    """Admin view-only user can read working-hours and leave, but gets 403 on mutations; user without admin gets 403 on all."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    doc, _ = _create_staff(client, full_name="Dr. HR Perm", username="dr_hrp_t1", role_names=["Doctor"])
    lv = client.post(
        "/api/leave",
        json={
            "staff_id": doc["id"],
            "leave_type_value": "Casual",
            "from_date": "2026-06-15",
            "to_date": "2026-06-15",
            "reason": "Seed leave for permission check",
        },
        headers=CSRF_HEADERS,
    ).json()["leave"]

    r_adm_vw = client.post("/api/roles", json={"name": "HR View Only"}, headers=CSRF_HEADERS).json()
    assert (
        client.put(
            f"/api/roles/{r_adm_vw['id']}/permissions",
            json={"grants": [{"permission_key": "admin", "level": "view"}]},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    _, pw_vw = _create_staff(client, full_name="HR Viewer", username="hr_vw_t1", role_names=["HR View Only"])
    _, pw_rec = _create_staff(client, full_name="HR NonAdmin", username="hr_rec_t1", role_names=["Reception"])

    c_vw = TestClient(client.app)
    c_no = TestClient(client.app)
    assert api_login(c_vw, "hr_vw_t1", pw_vw).status_code == 200
    assert api_login(c_no, "hr_rec_t1", pw_rec).status_code == 200

    # View-only reads succeed, non-admin reads 403
    assert c_vw.get(f"/api/staff/{doc['id']}/working-hours").status_code == 200
    assert c_vw.get("/api/leave").status_code == 200
    assert c_no.get(f"/api/staff/{doc['id']}/working-hours").status_code == 403
    assert c_no.get("/api/leave").status_code == 403

    # Both view-only and non-admin refused 403 on all HR write endpoints
    writes = [
        ("PUT", f"/api/staff/{doc['id']}/working-hours", {"rows": []}),
        ("POST", "/api/hr/working-hours/copy", {"from_staff_id": doc["id"], "to_staff_ids": [doc["id"]], "mode": "replace"}),
        ("POST", "/api/leave", {"staff_id": doc["id"], "leave_type_value": "Casual", "from_date": "2026-06-16", "to_date": "2026-06-16", "reason": "Unauthorized leave creation"}),
        ("POST", f"/api/leave/{lv['id']}/cancel", {"reason": "Unauthorized leave cancellation"}),
    ]
    for actor in (c_vw, c_no):
        for method, path, body in writes:
            assert actor.request(method, path, json=body, headers=CSRF_HEADERS).status_code == 403
