"""Phase C-1 Fix 4 tests: reassign clinician dialog server checks, preview endpoint, scope, and audit."""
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
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    EpisodeStatus,
    FollowupStatus,
)
from app.models.foundation import AuditLog, Branch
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


def _seed_episode_with_roles(
    engine,
    *,
    patient_id: int,
    episode_no: int = 1,
    assessing_doc_id: int | None = None,
    owner_doc_id: int | None = None,
    therapist_id: int | None = None,
    opened_at: datetime,
) -> int:
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=patient_id,
            episode_no=episode_no,
            title="Test Episode",
            status=EpisodeStatus.OPEN.value,
            opened_at=opened_at,
        )
        s.add(ep)
        s.flush()
        for role, sid in (
            ("assessing_doctor", assessing_doc_id),
            ("owner_doctor", owner_doc_id),
            ("treating_therapist", therapist_id),
        ):
            if sid is not None:
                s.add(EpisodeClinician(episode_id=ep.id, staff_id=sid, role=role, from_at=opened_at))
        s.commit()
        return ep.id


def test_c1_fix4_reassign_same_clinician_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Server refuses reassigning any episode role to the clinician who already holds it with 409 REASSIGN_SAME_CLINICIAN."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Same One", username="dr_same1", role_names=["Doctor"])
    ther1, _ = _create_staff(client, full_name="Ther. Same One", username="th_same1", role_names=["Therapist"])
    pt = _create_patient(client, full_name="Same Clinician Pt", phone="9876511001", aadhaar="2345 6789 1001")
    ep_id = _seed_episode_with_roles(
        engine,
        patient_id=pt["id"],
        assessing_doc_id=doc1["id"],
        owner_doc_id=doc1["id"],
        therapist_id=ther1["id"],
        opened_at=now_utc,
    )

    with Session(engine) as s:
        audit_before = s.scalar(select(func.count(AuditLog.id)))

    for role_key, sid in (("owner_doctor", doc1["id"]), ("treating_therapist", ther1["id"])):
        res = client.post(
            f"/api/episodes/{ep_id}/reassign",
            json={"role": role_key, "new_staff_id": sid, "reason": "Attempting same clinician reassignment"},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 409, res.text
        err = res.json()["error"]
        assert err["code"] == "REASSIGN_SAME_CLINICIAN"
        assert "already holds" in err["message"]

    with Session(engine) as s:
        assert s.scalar(select(func.count(AuditLog.id))) == audit_before


def test_c1_fix4_reassign_preview_lists_upcoming_booked_for_role(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preview endpoint returns upcoming booked appointments strictly for the current holder of the chosen role."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="DocOne", username="dr_prev1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="DocTwo", username="dr_prev2", role_names=["Doctor"])
    ther1, _ = _create_staff(client, full_name="TherOne", username="th_prev1", role_names=["Therapist"])
    _set_shifts(client, doc1["id"], [0, 1, 2])
    _set_shifts(client, doc2["id"], [0, 1, 2])
    pt = _create_patient(client, full_name="Preview Patient", phone="9876511002", aadhaar="2345 6789 1002")

    ep_id = _seed_episode_with_roles(
        engine,
        patient_id=pt["id"],
        assessing_doc_id=doc1["id"],
        owner_doc_id=doc2["id"],
        therapist_id=ther1["id"],
        opened_at=now_utc,
    )
    ep2_id = _seed_episode_with_roles(
        engine,
        patient_id=pt["id"],
        episode_no=2,
        assessing_doc_id=doc1["id"],
        opened_at=now_utc,
    )

    with Session(engine) as s:
        fu1 = Followup(episode_id=ep_id, check_label="Tue Check", due_on=tue, status=FollowupStatus.DUE.value)
        fu2 = Followup(episode_id=ep_id, check_label="Wed Check", due_on=wed, status=FollowupStatus.DUE.value)
        s.add_all([fu1, fu2])
        s.commit()
        fu1_id, fu2_id = fu1.id, fu2.id

    # Book upcoming booked appt for DocOne (tue) and one cancelled appt for DocTwo (mon 14:00), plus upcoming for DocTwo (wed)
    _a_doc1_tue = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu1_id},
        headers=CSRF_HEADERS,
    ).json()
    a_doc2_cancel = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc2["id"], "date": mon.isoformat(), "start_time": "14:00"},
        headers=CSRF_HEADERS,
    ).json()
    assert (
        client.post(
            f"/api/appointments/{a_doc2_cancel['id']}/cancel",
            json={"reason": "Cancelling slot before preview check"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    a_doc2_wed = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc2["id"], "date": wed.isoformat(), "start_time": "11:00", "followup_id": fu2_id},
        headers=CSRF_HEADERS,
    ).json()

    prev_owner = client.get(f"/api/episodes/{ep_id}/reassign-preview?role=owner_doctor")
    assert prev_owner.status_code == 200
    d2 = prev_owner.json()
    assert d2["current_staff_id"] == doc2["id"]
    assert d2["current_staff_name"] == "DocTwo"
    assert [a["id"] for a in d2["upcoming_booked_appointments"]] == [a_doc2_wed["id"]]
    assert d2["arrived_today_count"] == 0

    prev_ther = client.get(f"/api/episodes/{ep_id}/reassign-preview?role=treating_therapist")
    assert prev_ther.status_code == 200
    d3 = prev_ther.json()
    assert d3["current_staff_id"] == ther1["id"]
    assert d3["current_staff_name"] == "TherOne"
    assert d3["upcoming_booked_appointments"] == []

    prev_unassigned = client.get(f"/api/episodes/{ep2_id}/reassign-preview?role=owner_doctor")
    assert prev_unassigned.status_code == 200
    d4 = prev_unassigned.json()
    assert d4["current_staff_id"] is None
    assert d4["current_staff_name"] is None
    assert d4["upcoming_booked_appointments"] == []


def test_c1_fix4_reassign_arrived_appointments_untouched_and_today_flagged(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Arrived appointments today are flagged in preview and remain completely untouched across reassign."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Arrived Old", username="dr_arr_old", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Arrived New", username="dr_arr_new", role_names=["Doctor"])
    _set_shifts(client, doc1["id"], [0, 1])
    _set_shifts(client, doc2["id"], [0, 1])
    pt = _create_patient(client, full_name="Arrived Stay Pt", phone="9876511003", aadhaar="2345 6789 1003")

    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "09:30"},
        headers=CSRF_HEADERS,
    ).json()
    ci = client.post(f"/api/appointments/{bk['id']}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci.status_code == 200
    ep_id = ci.json()["episode"]["id"]

    with Session(engine) as s:
        s.add(
            EpisodeClinician(
                episode_id=ep_id,
                staff_id=doc1["id"],
                role="owner_doctor",
                from_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
            )
        )
        fu = Followup(episode_id=ep_id, check_label="Tue Check", due_on=tue, status=FollowupStatus.DUE.value)
        s.add(fu)
        s.commit()
        fu_id = fu.id

    a_tue = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu_id},
        headers=CSRF_HEADERS,
    ).json()

    prev = client.get(f"/api/episodes/{ep_id}/reassign-preview?role=owner_doctor").json()
    assert prev["arrived_today_count"] == 1
    assert [a["id"] for a in prev["upcoming_booked_appointments"]] == [a_tue["id"]]

    # Reassign moving upcoming booked appointment -> arrived appointment stays on doc1 and status='arrived'
    ra = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc2["id"],
            "reason": "Doctor handover after morning assessment",
            "move_future_appointments": False,
            "appointments": [{"appointment_id": a_tue["id"], "action": "move"}],
        },
        headers=CSRF_HEADERS,
    )
    assert ra.status_code == 200
    assert ra.json()["moved_appointment_ids"] == [a_tue["id"]]
    arr_detail = client.get(f"/api/appointments/{bk['id']}").json()
    assert arr_detail["staff_id"] == doc1["id"]
    assert arr_detail["status"] == "arrived"

    # Also verify passing an arrived appointment ID with action='move' is refused atomically
    pt2 = _create_patient(client, full_name="Arrived Guard Pt", phone="9876511004", aadhaar="2345 6789 1004")
    bk2 = client.post(
        "/api/appointments",
        json={"patient_id": pt2["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).json()
    ep2_id = client.post(f"/api/appointments/{bk2['id']}/check-in", json={}, headers=CSRF_HEADERS).json()["episode"]["id"]
    with Session(engine) as s:
        s.add(
            EpisodeClinician(
                episode_id=ep2_id,
                staff_id=doc1["id"],
                role="owner_doctor",
                from_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
            )
        )
        s.commit()
    bad_mv = client.post(
        f"/api/episodes/{ep2_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc2["id"],
            "reason": "Should refuse moving arrived appointment",
            "move_future_appointments": False,
            "appointments": [{"appointment_id": bk2["id"], "action": "move"}],
        },
        headers=CSRF_HEADERS,
    )
    assert bad_mv.status_code == 409
    assert bad_mv.json()["error"]["code"] == "REASSIGN_APPOINTMENT_CONFLICT"


def test_c1_fix4_reassign_atomic_move_and_keep_with_audit_before_after(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reassign move/keep updates appointments correctly and records before/after clinician snapshots in audit_log."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Audit Old", username="dr_aud_old", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Audit New", username="dr_aud_new", role_names=["Doctor"])
    doc3, _ = _create_staff(client, full_name="Dr. Audit Third", username="dr_aud_3", role_names=["Doctor"])
    for d in (doc1, doc2, doc3):
        _set_shifts(client, d["id"], [0, 1, 2])

    pt = _create_patient(client, full_name="Audit Snapshot Pt", phone="9876511005", aadhaar="2345 6789 1005")
    ep_id = _seed_episode_with_roles(engine, patient_id=pt["id"], owner_doc_id=doc1["id"], opened_at=now_utc)
    with Session(engine) as s:
        fu1 = Followup(episode_id=ep_id, check_label="Check 1", due_on=tue, status=FollowupStatus.DUE.value)
        fu2 = Followup(episode_id=ep_id, check_label="Check 2", due_on=wed, status=FollowupStatus.DUE.value)
        s.add_all([fu1, fu2])
        s.commit()
        fu1_id, fu2_id = fu1.id, fu2.id

    a1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu1_id},
        headers=CSRF_HEADERS,
    ).json()
    a2 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": wed.isoformat(), "start_time": "11:00", "followup_id": fu2_id},
        headers=CSRF_HEADERS,
    ).json()

    # Move both to doc2
    r_move = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc2["id"],
            "reason": "Moving ownership and upcoming reviews to Doc Two",
            "move_future_appointments": False,
            "appointments": [
                {"appointment_id": a1["id"], "action": "move"},
                {"appointment_id": a2["id"], "action": "move"},
            ],
        },
        headers=CSRF_HEADERS,
    )
    assert r_move.status_code == 200
    assert r_move.json()["moved_appointment_ids"] == [a1["id"], a2["id"]]
    assert r_move.json()["kept_appointment_ids"] == []
    assert client.get(f"/api/appointments/{a1['id']}").json()["staff_id"] == doc2["id"]
    assert client.get(f"/api/appointments/{a2['id']}").json()["staff_id"] == doc2["id"]

    with Session(engine) as s:
        aud = s.scalars(
            select(AuditLog)
            .where(AuditLog.action == "episode.reassign_clinician", AuditLog.entity_id == ep_id)
            .order_by(AuditLog.id.desc())
        ).first()
        assert aud is not None
        assert aud.before_json["staff_id"] == doc1["id"]
        assert aud.before_json["staff_name"] == "Dr. Audit Old"
        assert aud.after_json["staff_id"] == doc2["id"]
        assert aud.after_json["staff_name"] == "Dr. Audit New"
        assert aud.after_json["moved_appointment_ids"] == [a1["id"], a2["id"]]

    # Keep both when reassigning owner_doctor from doc2 to doc3
    r_keep = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc3["id"],
            "reason": "Handing over ownership while keeping scheduled reviews",
            "move_future_appointments": False,
            "appointments": [
                {"appointment_id": a1["id"], "action": "keep"},
                {"appointment_id": a2["id"], "action": "keep"},
            ],
        },
        headers=CSRF_HEADERS,
    )
    assert r_keep.status_code == 200
    assert r_keep.json()["moved_appointment_ids"] == []
    assert r_keep.json()["kept_appointment_ids"] == [a1["id"], a2["id"]]
    assert client.get(f"/api/appointments/{a1['id']}").json()["staff_id"] == doc2["id"]
    assert client.get(f"/api/appointments/{a2['id']}").json()["staff_id"] == doc2["id"]


def test_c1_fix4_reassign_conflict_409_lists_all_clashes_and_rolls_back(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """409 REASSIGN_APPOINTMENT_CONFLICT lists every clashing appointment with reason and rolls back cleanly."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    wed = mon + timedelta(days=2)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Clash Old", username="dr_cl_old", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Clash New", username="dr_cl_new", role_names=["Doctor"])
    _set_shifts(client, doc1["id"], [0, 1, 2])
    _set_shifts(client, doc2["id"], [0, 1, 2])

    pt = _create_patient(client, full_name="Clash Target", phone="9876511006", aadhaar="2345 6789 1006")
    pt_b1 = _create_patient(client, full_name="Blocker One", phone="9876511007", aadhaar="2345 6789 1007")
    pt_b2 = _create_patient(client, full_name="Blocker Two", phone="9876511008", aadhaar="2345 6789 1008")

    ep_id = _seed_episode_with_roles(engine, patient_id=pt["id"], owner_doc_id=doc1["id"], opened_at=now_utc)
    with Session(engine) as s:
        fu1 = Followup(episode_id=ep_id, check_label="Tue Check", due_on=tue, status=FollowupStatus.DUE.value)
        fu2 = Followup(episode_id=ep_id, check_label="Wed Check", due_on=wed, status=FollowupStatus.DUE.value)
        s.add_all([fu1, fu2])
        s.commit()
        fu1_id, fu2_id = fu1.id, fu2.id

    a1 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00", "followup_id": fu1_id},
        headers=CSRF_HEADERS,
    ).json()
    a2 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "follow_up", "staff_id": doc1["id"], "date": wed.isoformat(), "start_time": "11:00", "followup_id": fu2_id},
        headers=CSRF_HEADERS,
    ).json()

    # Block both slots on doc2
    assert client.post(
        "/api/appointments",
        json={"patient_id": pt_b1["id"], "kind": "assessment", "staff_id": doc2["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    ).status_code == 201
    assert client.post(
        "/api/appointments",
        json={"patient_id": pt_b2["id"], "kind": "assessment", "staff_id": doc2["id"], "date": wed.isoformat(), "start_time": "11:00"},
        headers=CSRF_HEADERS,
    ).status_code == 201

    with Session(engine) as s:
        audit_before = s.scalar(select(func.count(AuditLog.id)))

    res = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": doc2["id"],
            "reason": "Moving both appointments to busy clinician",
            "move_future_appointments": False,
            "appointments": [
                {"appointment_id": a1["id"], "action": "move"},
                {"appointment_id": a2["id"], "action": "move"},
            ],
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 409
    err = res.json()["error"]
    assert err["code"] == "REASSIGN_APPOINTMENT_CONFLICT"
    assert len(err["conflicts"]) == 2
    assert {c["appointment_id"] for c in err["conflicts"]} == {a1["id"], a2["id"]}
    assert all(bool(c["reason"]) and c["code"] for c in err["conflicts"])

    with Session(engine) as s:
        assert s.scalar(select(func.count(AuditLog.id))) == audit_before
        active_sid = s.scalar(
            select(EpisodeClinician.staff_id).where(EpisodeClinician.episode_id == ep_id, EpisodeClinician.to_at.is_(None))
        )
        assert active_sid == doc1["id"]


def test_c1_fix4_reassign_reason_bounds_10_to_500_refused(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reassign refuses reasons below 10 chars, above 500 chars, or spam with 422 VALIDATION_ERROR and accepts 10..500."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Reason One", username="dr_rsn1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Reason Two", username="dr_rsn2", role_names=["Doctor"])
    pt = _create_patient(client, full_name="Reason Pt", phone="9876511009", aadhaar="2345 6789 1009")
    ep_id = _seed_episode_with_roles(engine, patient_id=pt["id"], owner_doc_id=doc1["id"], opened_at=now_utc)

    with Session(engine) as s:
        audit_before = s.scalar(select(func.count(AuditLog.id)))

    for bad_reason in ("", "too short", "         ", "aaaaaaaaaaaa", ("ValidReason" * 46)[:501]):
        res = client.post(
            f"/api/episodes/{ep_id}/reassign",
            json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": bad_reason},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422, f"Expected 422 for reason len={len(bad_reason)}: {res.text}"
        err = res.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert "reason" in err["fields"]

    with Session(engine) as s:
        assert s.scalar(select(func.count(AuditLog.id))) == audit_before

    # Exact 10-char boundary succeeds
    ok10 = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": "1234567890"},
        headers=CSRF_HEADERS,
    )
    assert ok10.status_code == 200, ok10.text

    # Exact 500-char boundary succeeds
    ok500 = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc1["id"], "reason": ("Handover reason note. " * 25)[:500]},
        headers=CSRF_HEADERS,
    )
    assert ok500.status_code == 200, ok500.text


def test_c1_fix4_reassign_scope_out_of_scope_blocked_on_preview_and_reassign(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """A clinician with calendar.book edit who is outside the patient's scope gets 403 OUT_OF_SCOPE on both preview and reassign."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    scoped_role = client.post("/api/roles", json={"name": "Booking Doctor"}, headers=CSRF_HEADERS).json()
    assert (
        client.put(
            f"/api/roles/{scoped_role['id']}/permissions",
            json={
                "grants": [
                    {"permission_key": "patients.list", "level": "view"},
                    {"permission_key": "calendar.book", "level": "edit"},
                    {"permission_key": "assessment", "level": "edit"},
                    {"permission_key": "careplan.clinical", "level": "edit"},
                    {"permission_key": "progress_discharge", "level": "edit"},
                ]
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    doc_in, _ = _create_staff(client, full_name="Dr. In Scope", username="dr_inscope", role_names=["Doctor"])
    doc_out, pw_out = _create_staff(client, full_name="Dr. Out Scope", username="dr_outscope", role_names=["Booking Doctor"])
    pt = _create_patient(client, full_name="Scoped Episode Pt", phone="9876511010", aadhaar="2345 6789 1010")
    ep_id = _seed_episode_with_roles(engine, patient_id=pt["id"], owner_doc_id=doc_in["id"], opened_at=now_utc)

    c_out = TestClient(client.app)
    assert api_login(c_out, "dr_outscope", pw_out).status_code == 200

    with Session(engine) as s:
        audit_before = s.scalar(select(func.count(AuditLog.id)))

    prev = c_out.get(f"/api/episodes/{ep_id}/reassign-preview?role=owner_doctor")
    assert prev.status_code == 403
    assert prev.json()["error"]["code"] == "OUT_OF_SCOPE"

    ra = c_out.post(
        f"/api/episodes/{ep_id}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc_out["id"], "reason": "Unauthorized out of scope reassign"},
        headers=CSRF_HEADERS,
    )
    assert ra.status_code == 403
    assert ra.json()["error"]["code"] == "OUT_OF_SCOPE"

    with Session(engine) as s:
        assert s.scalar(select(func.count(AuditLog.id))) == audit_before


def test_c1_fix4_reassign_role_eligibility_enforced(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Doctor roles only accept bookable doctors and treating_therapist only accepts schedulable therapists."""
    client, engine, _ = api_env
    mon = date(2026, 6, 8)
    now_utc = datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)
    _freeze_utc(monkeypatch, now_utc)
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Elig", username="dr_elig", role_names=["Doctor"])
    ther1, _ = _create_staff(client, full_name="Ther. Elig", username="th_elig", role_names=["Therapist"])
    adm_only, _ = _create_staff(client, full_name="Admin Only", username="adm_elig", role_names=["Admin"])
    pt = _create_patient(client, full_name="Elig Pt", phone="9876511011", aadhaar="2345 6789 1011")
    ep_id = _seed_episode_with_roles(engine, patient_id=pt["id"], assessing_doc_id=doc1["id"], opened_at=now_utc)

    # Therapist and Admin refused for doctor role
    for bad_id in (ther1["id"], adm_only["id"]):
        res = client.post(
            f"/api/episodes/{ep_id}/reassign",
            json={"role": "owner_doctor", "new_staff_id": bad_id, "reason": "Invalid role eligibility test case"},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422
        assert "new_staff_id" in res.json()["error"]["fields"]

    # Doctor and Admin refused for treating_therapist role
    for bad_id in (doc1["id"], adm_only["id"]):
        res = client.post(
            f"/api/episodes/{ep_id}/reassign",
            json={"role": "treating_therapist", "new_staff_id": bad_id, "reason": "Invalid therapist eligibility test case"},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422
        assert "new_staff_id" in res.json()["error"]["fields"]

    # Valid therapist accepted for treating_therapist
    ok_th = client.post(
        f"/api/episodes/{ep_id}/reassign",
        json={"role": "treating_therapist", "new_staff_id": ther1["id"], "reason": "Assigning eligible treating therapist"},
        headers=CSRF_HEADERS,
    )
    assert ok_th.status_code == 200


def test_c1_fix4_reassign_preview_404_and_invalid_role(api_env) -> None:
    """Preview endpoint returns 404 for unknown episode and 422 for invalid role enum."""
    client, _engine, _ = api_env
    assert api_login(client).status_code == 200

    res_404 = client.get("/api/episodes/999999/reassign-preview?role=owner_doctor")
    assert res_404.status_code == 404
    assert res_404.json()["error"]["code"] == "EPISODE_NOT_FOUND"

    res_422 = client.get("/api/episodes/1/reassign-preview?role=invalid_role")
    assert res_422.status_code == 422
    assert res_422.json()["error"]["code"] == "VALIDATION_ERROR"


def test_c1_fix4_static_no_em_dash_and_strict_model(api_env) -> None:
    """Verify zero em dashes in C-1 Fix 4 files and StrictRequestModel extra=forbid on reassign."""
    client, _engine, _ = api_env
    assert api_login(client).status_code == 200

    targets = [
        V2_DIR / "frontend" / "js" / "screens" / "patient_record.js",
        V2_DIR / "backend" / "app" / "services" / "episode_service.py",
        V2_DIR / "backend" / "app" / "routers" / "calendar.py",
        V2_DIR / "backend" / "app" / "schemas" / "calendar.py",
        V2_DIR / "docs" / "ASSUMPTIONS.md",
        V2_DIR / "docs" / "C1_FIX4_TEST_MAP.md",
        V2_DIR / "scripts" / "smoke_frontend_c1_fix4.mjs",
        V2_DIR / "backend" / "tests" / "test_c1_fix4.py",
        V2_DIR / "backend" / "tests" / "test_c1_fix4_frontend.py",
    ]
    for path in targets:
        if path.exists():
            text = path.read_text(encoding="utf-8")
            assert "\u2014" not in text, f"Found em dash in {path}"

    # Extra unknown field rejected by StrictRequestModel
    res = client.post(
        "/api/episodes/1/reassign",
        json={
            "role": "owner_doctor",
            "new_staff_id": 1,
            "reason": "Strict model extra field rejection check",
            "unexpected_flag": True,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"
