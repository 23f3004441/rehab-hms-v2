"""Comprehensive Phase P-1 verification tests for Patients, Registration, Scope, Enquiries, and Static Assets."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import utc_now
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import Invoice
from app.models.clinical import Appointment, Episode, EpisodeClinician
from app.models.foundation import AuditLog, Branch, Staff
from app.models.patients import Enquiry, Patient, PatientAllergy, PatientGuardian
from app.services import patient_service
from tests.conftest import CSRF_HEADERS, api_login, create_staff


def _create_user_with_role(
    client: TestClient,
    *,
    full_name: str,
    username: str,
    role_name: str,
    password: str = "UserPass#1234",
) -> dict:
    client.cookies.clear()
    assert api_login(client).status_code == 200
    roles = {r["name"]: r["id"] for r in client.get("/api/roles").json()}
    resp = client.post(
        "/api/staff",
        json={
            "full_name": full_name,
            "username": username,
            "role_ids": [roles[role_name]],
        },
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 201, resp.text
    temp_pw = resp.json()["temporary_password"]
    staff_data = resp.json()["staff"]

    client.cookies.clear()
    assert api_login(client, username=username, password=temp_pw).status_code == 200
    ch = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": password},
        headers=CSRF_HEADERS,
    )
    assert ch.status_code == 200, ch.text
    client.cookies.clear()
    return staff_data


def _adult_payload(**overrides) -> dict:
    base = {
        "full_name": "Arjun Mehta",
        "date_of_birth": "1990-05-14",
        "sex": "male",
        "phone": "+91 98765 43210",
        "address_line": "12 MG Road",
        "city": "Bengaluru",
        "state": "Karnataka",
        "pincode": "560001",
        "id_type_value": "Aadhaar",
        "id_number": "2345 6789 0123",
    }
    base.update(overrides)
    return base


def _child_payload(**overrides) -> dict:
    base = {
        "full_name": "Aarav Sharma",
        "date_of_birth": "2018-04-10",
        "sex": "male",
        "phone": "9876500001",
        "address_line": "45 Indiranagar",
        "city": "Bengaluru",
        "guardians": [
            {
                "name": "Neha Sharma",
                "phone": "+91 98765 00001",
                "relationship_value": "Mother",
                "is_primary": True,
            }
        ],
    }
    base.update(overrides)
    return base


def test_p1_registration_rules_identity_age_and_codes(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    opts = client.get("/api/patients/options").json()
    assert [x["value"] for x in opts["id_types"]] == ["Aadhaar", "Passport", "Other"]
    assert len(opts["referral_sources"]) == 11
    assert any(x["value"] == "Mother" for x in opts["guardian_relationships"])

    # 1. Adult with Aadhaar (normalizes phone + Aadhaar, keeps raw id_number, PT-000001)
    r1 = client.post("/api/patients", json=_adult_payload(), headers=CSRF_HEADERS)
    assert r1.status_code == 201, r1.text
    d1 = r1.json()
    assert d1["code"] == "PT-000001"
    assert d1["phone"] == "9876543210"
    assert d1["id_number"] == "2345 6789 0123"
    assert d1["id_number_norm"] == "234567890123"
    assert "qr_token" not in d1

    # 2. Aadhaar not 12 digits rejected
    r_bad_aadhaar = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Bad Aadhaar", phone="9876543211", id_number="12345"),
        headers=CSRF_HEADERS,
    )
    assert r_bad_aadhaar.status_code == 422

    # 3. Adult without ID rejected
    r_no_id = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="No ID Adult",
            phone="9876543212",
            id_type_value=None,
            id_number=None,
        ),
        headers=CSRF_HEADERS,
    )
    assert r_no_id.status_code == 422

    # 4. Adult with no_id_basis attempt rejected
    r_adult_basis = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Adult Basis",
            phone="9876543213",
            id_type_value=None,
            id_number=None,
            no_id_basis="child_with_guardian",
        ),
        headers=CSRF_HEADERS,
    )
    assert r_adult_basis.status_code == 422

    # 5. Passport accepted and uppercased; Passport with spaces rejected
    r_pass_bad = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Bad Passport",
            phone="9876543214",
            id_type_value="Passport",
            id_number="ab 12345",
        ),
        headers=CSRF_HEADERS,
    )
    assert r_pass_bad.status_code == 422

    r_pass = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Foreign Visitor",
            phone="9876543215",
            id_type_value="Passport",
            id_number="k9182abc",
        ),
        headers=CSRF_HEADERS,
    )
    assert r_pass.status_code == 201, r_pass.text
    d2 = r_pass.json()
    assert d2["code"] == "PT-000002"
    assert d2["id_number_norm"] == "K9182ABC"
    assert d2["id_number"] == "k9182abc"

    # 6. Age entry converts to Jan 1 valid date
    r_age = client.post(
        "/api/patients",
        json={
            "full_name": "Age Entry Patient",
            "age_years": 40,
            "sex": "female",
            "phone": "9876543216",
            "address_line": "10 Residency Rd",
            "city": "Bengaluru",
            "id_type_value": "Other",
            "id_number": "FOR998877",
        },
        headers=CSRF_HEADERS,
    )
    assert r_age.status_code == 201, r_age.text
    d3 = r_age.json()
    assert d3["code"] == "PT-000003"
    assert d3["date_of_birth"].endswith("-01-01")

    # 7. Child without guardian rejected
    r_child_no_g = client.post(
        "/api/patients",
        json=_child_payload(guardians=[]),
        headers=CSRF_HEADERS,
    )
    assert r_child_no_g.status_code == 422

    # 8. Child without ID with guardian saved with dedupe_key
    r_child = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS)
    assert r_child.status_code == 201, r_child.text
    c_data = r_child.json()
    assert c_data["no_id_basis"] == "child_with_guardian"
    assert len(c_data["guardians"]) == 1
    assert c_data["guardians"][0]["is_primary"] is True

    # 9. Child WITH ID and guardian saved cleanly
    r_child_id = client.post(
        "/api/patients",
        json=_child_payload(
            full_name="Kabir Verma",
            date_of_birth="2015-08-20",
            phone="9876500002",
            id_type_value="Aadhaar",
            id_number="9988 7766 5544",
            guardians=[{"name": "Ritu Verma", "phone": "9876500002", "relationship_value": "Mother", "is_primary": True}],
        ),
        headers=CSRF_HEADERS,
    )
    assert r_child_id.status_code == 201, r_child_id.text
    assert r_child_id.json()["id_number_norm"] == "998877665544"
    assert r_child_id.json()["no_id_basis"] is None

    # Verify registration creates NO invoice, NO appointment, NO episode, and saved dedupe_key in DB
    with Session(engine) as session:
        assert session.scalar(select(func.count(Invoice.id))) == 0
        assert session.scalar(select(func.count(Appointment.id))) == 0
        assert session.scalar(select(func.count(Episode.id))) == 0
        child_row = session.get(Patient, c_data["id"])
        assert child_row is not None
        assert child_row.dedupe_key == "9876500001|aarav sharma|2018-04-10"
        assert len(child_row.qr_token) >= 32


def test_p1_duplicates_siblings_override_and_race_integrity(api_env, monkeypatch) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Register baseline adult and child
    p1 = client.post("/api/patients", json=_adult_payload(), headers=CSRF_HEADERS).json()
    c1 = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS).json()
    assert p1["code"] == "PT-000001"

    # Check duplicate blur endpoint
    chk = client.post(
        "/api/patients/check-duplicate",
        json={
            "full_name": "Arjun Mehta",
            "phone": "9876543210",
            "id_type_value": "Aadhaar",
            "id_number": "234567890123",
        },
        headers=CSRF_HEADERS,
    )
    assert chk.status_code == 200
    assert chk.json()["already_registered"]["id"] == p1["id"]

    # Same Aadhaar twice -> 409 ALREADY_REGISTERED and creates nothing
    dup_aadhaar = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Different Name", phone="9999988888", id_number="234567890123"),
        headers=CSRF_HEADERS,
    )
    assert dup_aadhaar.status_code == 409
    err_body = dup_aadhaar.json()["error"]
    assert err_body["code"] == "ALREADY_REGISTERED"
    assert err_body["patient"]["id"] == p1["id"]
    assert err_body["patient"]["code"] == p1["code"]
    assert err_body["patient"]["masked_phone"] == "******3210"

    # Same child twice (guardian phone + name + dob) -> 409 ALREADY_REGISTERED
    dup_child = client.post(
        "/api/patients",
        json=_child_payload(phone="9111122222"),
        headers=CSRF_HEADERS,
    )
    assert dup_child.status_code == 409
    assert dup_child.json()["error"]["code"] == "ALREADY_REGISTERED"
    assert dup_child.json()["error"]["patient"]["id"] == c1["id"]

    # Siblings sharing guardian phone + patient phone with different names & DOB do NOT collide and do NOT warn
    sib = client.post(
        "/api/patients",
        json=_child_payload(
            full_name="Diya Sharma",
            date_of_birth="2020-09-12",
            sex="female",
        ),
        headers=CSRF_HEADERS,
    )
    assert sib.status_code == 201, sib.text

    # Possible duplicate warning: same phone + similar name (same first token), different ID
    poss = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Arjun Kumar",
            phone="9876543210",
            id_type_value="Aadhaar",
            id_number="334455667788",
        ),
        headers=CSRF_HEADERS,
    )
    assert poss.status_code == 409
    assert poss.json()["error"]["code"] == "POSSIBLE_DUPLICATE"
    cands = poss.json()["error"]["candidates"]
    assert len(cands) == 1 and cands[0]["id"] == p1["id"]

    # Confirm override saves patient and writes registration_duplicate_override audit row
    confirmed = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Arjun Kumar",
            phone="9876543210",
            id_type_value="Aadhaar",
            id_number="334455667788",
            confirm_not_duplicate=True,
        ),
        headers=CSRF_HEADERS,
    )
    assert confirmed.status_code == 201, confirmed.text
    conf_id = confirmed.json()["id"]

    with Session(engine) as session:
        override_audit = session.scalar(
            select(AuditLog).where(
                AuditLog.patient_id == conf_id,
                AuditLog.action == "registration_duplicate_override",
            )
        )
        assert override_audit is not None
        assert p1["id"] in override_audit.after_json["candidate_ids"]

    # IntegrityError race simulation: bypass Python pre-check so DB unique constraint triggers 409 ALREADY_REGISTERED (not 500)
    monkeypatch.setattr(patient_service, "_find_exact_existing_patient", lambda *a, **kw: None if kw.get("exclude_patient_id") is None and a == () else None)
    orig_find = patient_service._find_exact_existing_patient
    calls = {"count": 0}

    def _race_find(db_s, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return orig_find(db_s, **kwargs)

    # Reset real reference cleanly using saved module ref
    from sqlalchemy import func as sa_func
    def _real_lookup(db_s, *, id_type_value, id_number_norm, dedupe_key, exclude_patient_id=None):
        if id_type_value and id_number_norm:
            return db_s.scalar(
                select(Patient).where(
                    sa_func.lower(Patient.id_type_value) == id_type_value.lower(),
                    Patient.id_number_norm == id_number_norm,
                )
            )
        return None

    def _fake_race_lookup(db_s, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return _real_lookup(db_s, **kwargs)

    monkeypatch.setattr(patient_service, "_find_exact_existing_patient", _fake_race_lookup)
    race_resp = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Race Test", phone="9123456789", id_number="234567890123"),
        headers=CSRF_HEADERS,
    )
    assert race_resp.status_code == 409
    assert race_resp.json()["error"]["code"] == "ALREADY_REGISTERED"
    assert race_resp.json()["error"]["patient"]["id"] == p1["id"]


def test_p1_scope_break_glass_and_view_audit_throttle(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    recep = _create_user_with_role(client, full_name="Recep One", username="recep_p1", role_name="Reception")
    doc_staff = _create_user_with_role(client, full_name="Dr Scope", username="doc_p1", role_name="Doctor")
    pharm = _create_user_with_role(client, full_name="Pharm One", username="pharm_p1", role_name="Pharmacist")
    lab = _create_user_with_role(client, full_name="Lab One", username="lab_p1", role_name="Lab technician")

    # Log in as Admin to create 3 patients and assign 1 episode to Doctor
    client.cookies.clear()
    assert api_login(client).status_code == 200
    p_assigned = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Assigned Patient", phone="9000000001", id_number="211122223331"),
        headers=CSRF_HEADERS,
    ).json()
    p_other = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Other Patient", phone="9000000002", id_number="211122223332"),
        headers=CSRF_HEADERS,
    ).json()
    p_third = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Third Patient", phone="9000000003", id_number="211122223333"),
        headers=CSRF_HEADERS,
    ).json()

    with Session(engine) as session:
        branch = session.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(
            code=next_code(session, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=p_assigned["id"],
            episode_no=1,
            title="Knee Rehab",
        )
        session.add(ep)
        session.flush()
        session.add(
            EpisodeClinician(
                episode_id=ep.id,
                staff_id=doc_staff["id"],
                role="owner_doctor",
                from_at=utc_now() - timedelta(hours=1),
            )
        )
        session.commit()

    # Reception sees all 3
    client.cookies.clear()
    assert api_login(client, username="recep_p1", password="UserPass#1234").status_code == 200
    r_list = client.get("/api/patients").json()
    assert r_list["total"] == 3

    # Pharmacist & Lab technician are denied directory access (empty scope/403)
    for uname in ("pharm_p1", "lab_p1"):
        client.cookies.clear()
        assert api_login(client, username=uname, password="UserPass#1234").status_code == 200
        assert client.get("/api/patients").status_code == 403
        assert client.get(f"/api/patients/{p_assigned['id']}").status_code == 403

    # Doctor sees only assigned patient
    client.cookies.clear()
    assert api_login(client, username="doc_p1", password="UserPass#1234").status_code == 200
    d_list = client.get("/api/patients").json()
    assert [x["id"] for x in d_list["items"]] == [p_assigned["id"]]

    # Doctor outside scope without break_glass -> 403 OUT_OF_SCOPE with can_break_glass=False
    denied = client.get(f"/api/patients/{p_other['id']}")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "OUT_OF_SCOPE"
    assert denied.json()["error"]["can_break_glass"] is False
    assert "full_name" not in denied.text

    # Grant patients.break_glass to Doctor role via Admin -> now can_break_glass=True and break-glass opens only p_other
    client.cookies.clear()
    assert api_login(client).status_code == 200
    roles = {r["name"]: r for r in client.get("/api/roles").json()}
    doc_role = roles["Doctor"]
    new_perms = dict(doc_role["permissions"])
    new_perms["patients.break_glass"] = "yes"
    grants_payload = [{"permission_key": k, "level": v} for k, v in new_perms.items()]
    assert client.put(f"/api/roles/{doc_role['id']}/permissions", json={"grants": grants_payload}, headers=CSRF_HEADERS).status_code == 200

    client.cookies.clear()
    assert api_login(client, username="doc_p1", password="UserPass#1234").status_code == 200
    denied2 = client.get(f"/api/patients/{p_other['id']}")
    assert denied2.status_code == 403
    assert denied2.json()["error"]["code"] == "OUT_OF_SCOPE"
    assert denied2.json()["error"]["can_break_glass"] is True

    bg = client.post(
        f"/api/patients/{p_other['id']}/break-glass",
        json={"reason": "Emergency handover review required"},
        headers=CSRF_HEADERS,
    )
    assert bg.status_code == 200
    g1 = client.get(f"/api/patients/{p_other['id']}")
    assert g1.status_code == 200
    g2 = client.get(f"/api/patients/{p_other['id']}")
    assert g2.status_code == 200
    assert client.get(f"/api/patients/{p_third['id']}").status_code == 403

    # Verify patient_viewed audit is throttled to 1 row per user per patient per 10 minutes
    with Session(engine) as session:
        view_count = session.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "patient_viewed",
                AuditLog.staff_id == doc_staff["id"],
                AuditLog.patient_id == p_other["id"],
            )
        )
        assert view_count == 1


def test_p1_list_search_masking_not_yet_booked_and_pagination(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Set unattended_registration_flag_days to 5
    assert client.put("/api/settings/unattended_registration_flag_days", json={"value": 5}, headers=CSRF_HEADERS).status_code == 200

    # Create 27 patients to verify pagination (page_size 25) and search/masking/not-yet-booked
    created = []
    for i in range(1, 28):
        tag = "".join(chr(65 + int(ch)) for ch in f"{i:02d}")
        resp = client.post(
            "/api/patients",
            json=_adult_payload(
                full_name=f"Patient Number {tag}",
                phone=f"987654{i:04d}",
                id_number=f"55000000{i:04d}",
            ),
            headers=CSRF_HEADERS,
        )
        assert resp.status_code == 201, resp.text
        created.append(resp.json())

    # Backdate Patient 1 and Patient 2 to 6 days ago; give Patient 2 an appointment
    with Session(engine) as session:
        old_dt = utc_now() - timedelta(days=6)
        p1 = session.get(Patient, created[0]["id"])
        p2 = session.get(Patient, created[1]["id"])
        p3 = session.get(Patient, created[2]["id"])
        assert p1 and p2 and p3
        p1.registered_at = old_dt
        p2.registered_at = old_dt
        p3.registered_at = utc_now() - timedelta(days=2)  # < 5 days ago
        branch = session.scalar(select(Branch).limit(1))
        staff = session.scalar(select(Staff).limit(1))
        assert branch and staff
        session.add(
            Appointment(
                code=next_code(session, CODE_PREFIXES["appointment"]),
                branch_id=branch.id,
                patient_id=p2.id,
                kind="assessment",
                staff_id=staff.id,
                starts_at=utc_now(),
                ends_at=utc_now() + timedelta(minutes=45),
                location="opd",
                status="booked",
            )
        )
        session.commit()

    page1 = client.get("/api/patients?page=1&page_size=25").json()
    page2 = client.get("/api/patients?page=2&page_size=25").json()
    assert page1["total"] == 27
    assert len(page1["items"]) == 25
    assert len(page2["items"]) == 2
    assert page1["not_yet_booked_count"] == 1
    assert "qr_token" not in json.dumps(page1)

    # Search by name, phone, code, and last ID digits + verify masked fields
    for query in ("Patient Number BH", "9876540017", created[16]["code"], "0017"):
        res = client.get(f"/api/patients?q={query}").json()
        assert res["total"] >= 1
        hit = next(x for x in res["items"] if x["id"] == created[16]["id"])
        assert hit["masked_phone"] == "******0017"
        assert hit["masked_id"] == "********0017"

    # Filter not_yet_booked=true returns only Patient 1
    nyb = client.get("/api/patients?not_yet_booked=true").json()
    assert [x["id"] for x in nyb["items"]] == [created[0]["id"]]
    assert nyb["items"][0]["not_yet_booked"] is True


def test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    _create_user_with_role(client, full_name="Recep Edit", username="recep_ed", role_name="Reception")

    assert api_login(client).status_code == 200
    adult = client.post("/api/patients", json=_adult_payload(), headers=CSRF_HEADERS).json()
    other = client.post(
        "/api/patients",
        json=_adult_payload(full_name="Second Adult", phone="9111111111", id_number="444455556666"),
        headers=CSRF_HEADERS,
    ).json()
    child = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS).json()

    # Demographic edit without reason succeeds and writes exactly 1 audit row
    with Session(engine) as session:
        before_cnt = session.scalar(select(func.count(AuditLog.id)))

    ed_city = client.put(
        f"/api/patients/{adult['id']}",
        json={"city": "Mysuru"},
        headers=CSRF_HEADERS,
    )
    assert ed_city.status_code == 200 and ed_city.json()["city"] == "Mysuru"

    with Session(engine) as session:
        after_cnt = session.scalar(select(func.count(AuditLog.id)))
        assert after_cnt - before_cnt == 1

    # Changing ID or DOB without reason -> 422; with >=10 char reason -> 200 with before/after audit
    no_reason = client.put(
        f"/api/patients/{adult['id']}",
        json={"date_of_birth": "1991-05-14"},
        headers=CSRF_HEADERS,
    )
    assert no_reason.status_code == 422

    # Changing ID to existing patient's ID -> 409 ALREADY_REGISTERED
    dup_edit = client.put(
        f"/api/patients/{adult['id']}",
        json={"id_type_value": "Aadhaar", "id_number": "444455556666", "reason": "Correcting patient ID entry"},
        headers=CSRF_HEADERS,
    )
    assert dup_edit.status_code == 409
    assert dup_edit.json()["error"]["code"] == "ALREADY_REGISTERED"

    with_reason = client.put(
        f"/api/patients/{adult['id']}",
        json={"date_of_birth": "1991-05-14", "reason": "Verified birth certificate"},
        headers=CSRF_HEADERS,
    )
    assert with_reason.status_code == 200
    with Session(engine) as session:
        upd_audit = session.scalars(
            select(AuditLog)
            .where(AuditLog.patient_id == adult["id"], AuditLog.action == "patient.update")
            .order_by(AuditLog.id.desc())
        ).first()
        assert upd_audit is not None
        assert upd_audit.before_json["date_of_birth"] == "1990-05-14"
        assert upd_audit.after_json["date_of_birth"] == "1991-05-14"

    # Guardians: under 18 must keep at least 1 guardian; add second, deactivate first -> second becomes primary
    g1_id = child["guardians"][0]["id"]
    cannot_drop = client.post(
        f"/api/patients/{child['id']}/guardians/{g1_id}/deactivate",
        json={"reason": "Last guardian check"},
        headers=CSRF_HEADERS,
    )
    assert cannot_drop.status_code == 409

    g2 = client.post(
        f"/api/patients/{child['id']}/guardians",
        json={"name": "Vikram Sharma", "phone": "9876500099", "relationship_value": "Father", "is_primary": False},
        headers=CSRF_HEADERS,
    )
    assert g2.status_code == 201
    g2_id = g2.json()["id"]

    g2_upd = client.put(
        f"/api/patients/{child['id']}/guardians/{g2_id}",
        json={"name": "Vikram S."},
        headers=CSRF_HEADERS,
    )
    assert g2_upd.status_code == 200 and g2_upd.json()["name"] == "Vikram S."

    deact_g1 = client.post(
        f"/api/patients/{child['id']}/guardians/{g1_id}/deactivate",
        json={"reason": "Transferred primary responsibility"},
        headers=CSRF_HEADERS,
    )
    assert deact_g1.status_code == 200
    assert deact_g1.json()["is_primary"] is False
    assert deact_g1.json()["is_active"] is False
    assert deact_g1.json()["deactivated_at"] is not None
    assert deact_g1.json()["deactivated_by_staff_id"] is not None
    child_refreshed = client.get(f"/api/patients/{child['id']}").json()
    assert len(child_refreshed["guardians"]) == 1  # Active guardians only by default
    assert child_refreshed["guardians"][0]["id"] == g2_id
    assert child_refreshed["guardians"][0]["is_primary"] is True
    child_with_all = client.get(
        f"/api/patients/{child['id']}?include_inactive_guardians=true"
    ).json()
    assert len(child_with_all["guardians"]) == 2  # Never deleted

    # Allergies: add, edit, deactivate
    al = client.post(
        f"/api/patients/{adult['id']}/allergies",
        json={"substance": "Penicillin", "reaction": "Anaphylaxis", "severity": "severe"},
        headers=CSRF_HEADERS,
    )
    assert al.status_code == 201
    al_id = al.json()["id"]
    assert client.get(f"/api/patients/{adult['id']}").json()["has_severe_allergy"] is True

    al_off = client.put(
        f"/api/patients/{adult['id']}/allergies/{al_id}",
        json={"severity": "moderate", "is_active": False},
        headers=CSRF_HEADERS,
    )
    assert al_off.status_code == 200 and al_off.json()["is_active"] is False
    assert client.get(f"/api/patients/{adult['id']}").json()["has_severe_allergy"] is False

    # Deactivate / reactivate: Admin only (Reception forbidden), reason mandatory, inactive stays searchable
    client.cookies.clear()
    assert api_login(client, username="recep_ed", password="UserPass#1234").status_code == 200
    assert client.post(f"/api/patients/{adult['id']}/deactivate", json={"reason": "Moved away"}, headers=CSRF_HEADERS).status_code == 403

    client.cookies.clear()
    assert api_login(client).status_code == 200
    assert client.post(f"/api/patients/{adult['id']}/deactivate", json={"reason": "x"}, headers=CSRF_HEADERS).status_code == 422
    deact = client.post(f"/api/patients/{adult['id']}/deactivate", json={"reason": "Patient relocated"}, headers=CSRF_HEADERS)
    assert deact.status_code == 200 and deact.json()["status"] == "inactive"

    search_inactive = client.get("/api/patients?status=inactive").json()
    assert any(p["id"] == adult["id"] for p in search_inactive["items"])

    react = client.post(f"/api/patients/{adult['id']}/reactivate", json={"reason": "Returned for rehab"}, headers=CSRF_HEADERS)
    assert react.status_code == 200 and react.json()["status"] == "active"


def test_p1_enquiries_lifecycle_and_atomic_conversion(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    e1 = client.post(
        "/api/enquiries",
        json={"name": "Meera Nair", "phone": "+91 98450 11223", "source_value": "Phone Enquiry", "need": "Post-TKR rehab"},
        headers=CSRF_HEADERS,
    )
    assert e1.status_code == 201, e1.text
    e1_data = e1.json()
    assert e1_data["code"] == "ENQ-000001"
    assert e1_data["status"] == "open"
    assert e1_data["phone"] == "9845011223"

    # Follow up moves open -> follow_up
    fu = client.post(
        f"/api/enquiries/{e1_data['id']}/followups",
        json={"note": "Confirmed availability for assessment tomorrow"},
        headers=CSRF_HEADERS,
    )
    assert fu.status_code == 200
    assert fu.json()["status"] == "follow_up"
    assert fu.json()["followup_count"] == 1

    # Register patient with enquiry_id sets converted_patient_id and status=converted in same transaction
    conv_pt = client.post(
        "/api/patients",
        json=_adult_payload(
            full_name="Meera Nair",
            phone=e1_data["phone"],
            id_type_value="Aadhaar",
            id_number="777788889999",
            enquiry_id=e1_data["id"],
        ),
        headers=CSRF_HEADERS,
    )
    assert conv_pt.status_code == 201, conv_pt.text
    pt_data = conv_pt.json()

    e1_after = client.get(f"/api/enquiries/{e1_data['id']}").json()
    assert e1_after["status"] == "converted"
    assert e1_after["converted_patient_id"] == pt_data["id"]

    # Second enquiry: ENQ-000002 -> mark lost (reason mandatory) and test direct convert endpoint on third
    e2 = client.post("/api/enquiries", json={"name": "Suresh Rao", "phone": "9845099887"}, headers=CSRF_HEADERS).json()
    assert e2["code"] == "ENQ-000002"
    assert client.post(f"/api/enquiries/{e2['id']}/lost", json={"reason": ""}, headers=CSRF_HEADERS).status_code == 422
    lost = client.post(f"/api/enquiries/{e2['id']}/lost", json={"reason": "Chose clinic near home"}, headers=CSRF_HEADERS)
    assert lost.status_code == 200 and lost.json()["status"] == "lost"

    e3 = client.post("/api/enquiries", json={"name": "Kavita Das", "phone": "9845077665"}, headers=CSRF_HEADERS).json()
    assert e3["code"] == "ENQ-000003"
    conv_direct = client.post(
        f"/api/enquiries/{e3['id']}/convert",
        json={"patient_id": pt_data["id"]},
        headers=CSRF_HEADERS,
    )
    assert conv_direct.status_code == 200 and conv_direct.json()["converted_patient_id"] == pt_data["id"]


def test_p1_static_smoke_and_no_em_dash_in_v2(api_env) -> None:
    client, _engine, _url = api_env
    for asset in (
        "/js/api.js",
        "/js/shell.js",
        "/js/screens/patients.js",
        "/js/screens/patient_register.js",
        "/js/screens/patient_record.js",
        "/css/app.css",
    ):
        resp = client.get(asset)
        assert resp.status_code == 200, asset
        assert "http://" not in resp.text and "https://" not in resp.text

    v2_root = Path(__file__).resolve().parents[2]
    em_dash = "\u2014"
    checked = 0
    for path in v2_root.rglob("*"):
        if not path.is_file() or any(part in {".venv", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix in {".py", ".js", ".html", ".css", ".md", ".txt", ".ini"}:
            content = path.read_text(encoding="utf-8")
            checked += 1
            assert em_dash not in content, f"Em dash found in {path}"
    assert checked > 20


# ---- Phase P-1b Dedicated Proof Tests (granular per-requirement assertions + step 2 behaviour) ----


def test_p1b_approximate_dob_saved_shown_and_cleared_on_exact_edit(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Register via "Enter age instead" / dob_is_approximate=True
    r = client.post(
        "/api/patients",
        json={
            "full_name": "Approx Dob Patient",
            "date_of_birth": "1986-01-01",
            "dob_is_approximate": True,
            "sex": "female",
            "phone": "+91 98000 11111",
            "address_line": "8 Church Street",
            "city": "Bengaluru",
            "id_type_value": "Aadhaar",
            "id_number": "221234345656",
        },
        headers=CSRF_HEADERS,
    )
    assert r.status_code == 201, r.text
    pt = r.json()
    assert pt["dob_is_approximate"] is True

    # Verify list API and detail API both carry dob_is_approximate=True
    lst = client.get(f"/api/patients?q={pt['code']}").json()
    assert lst["items"][0]["dob_is_approximate"] is True
    detail = client.get(f"/api/patients/{pt['id']}").json()
    assert detail["dob_is_approximate"] is True

    # Editing DOB to an exact date (with >=10 char reason) clears dob_is_approximate to False
    upd = client.put(
        f"/api/patients/{pt['id']}",
        json={"date_of_birth": "1986-08-19", "reason": "Obtained exact Aadhaar birth date"},
        headers=CSRF_HEADERS,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["dob_is_approximate"] is False
    with Session(engine) as session:
        row = session.get(Patient, pt["id"])
        assert row is not None and row.dob_is_approximate is False
        audit_row = session.scalars(
            select(AuditLog)
            .where(AuditLog.patient_id == pt["id"], AuditLog.action == "patient.update")
            .order_by(AuditLog.id.desc())
        ).first()
        assert audit_row is not None
        assert audit_row.before_json["dob_is_approximate"] is True
        assert audit_row.after_json["dob_is_approximate"] is False


def test_p1b_guardian_removal_hidden_default_visible_flag_and_earliest_primary_reassigned(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    child = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS).json()
    g1_id = child["guardians"][0]["id"]
    g2 = client.post(
        f"/api/patients/{child['id']}/guardians",
        json={"name": "Ramesh Sharma", "phone": "9876500012", "relationship_value": "Father", "is_primary": False},
        headers=CSRF_HEADERS,
    ).json()
    g3 = client.post(
        f"/api/patients/{child['id']}/guardians",
        json={"name": "Meena Sharma", "phone": "9876500013", "relationship_value": "Guardian", "is_primary": False},
        headers=CSRF_HEADERS,
    ).json()

    # Remove primary guardian g1 -> is_active=False, deactivated_at & deactivated_by_staff_id set, earliest active g2 promoted & audited
    rem = client.post(
        f"/api/patients/{child['id']}/guardians/{g1_id}/deactivate",
        json={"reason": "Primary guardian unavailable"},
        headers=CSRF_HEADERS,
    )
    assert rem.status_code == 200, rem.text
    rem_data = rem.json()
    assert rem_data["is_active"] is False
    assert rem_data["is_primary"] is False
    assert rem_data["deactivated_at"] is not None
    assert rem_data["deactivated_by_staff_id"] is not None

    # Default GET omits removed guardian
    default_rec = client.get(f"/api/patients/{child['id']}").json()
    assert [g["id"] for g in default_rec["guardians"]] == [g2["id"], g3["id"]]
    assert default_rec["guardians"][0]["is_primary"] is True

    # Flagged GET includes removed guardian
    flagged_rec = client.get(f"/api/patients/{child['id']}?include_inactive_guardians=true").json()
    assert len(flagged_rec["guardians"]) == 3
    removed = next(g for g in flagged_rec["guardians"] if g["id"] == g1_id)
    assert removed["is_active"] is False and removed["deactivated_at"] is not None

    # Check dedupe_key updated to active primary g2 and reassignment audit row exists
    with Session(engine) as session:
        p_row = session.get(Patient, child["id"])
        assert p_row is not None and p_row.dedupe_key == "9876500012|aarav sharma|2018-04-10"
        reassigned_audit = session.scalar(
            select(AuditLog).where(
                AuditLog.patient_id == child["id"],
                AuditLog.entity_id == g2["id"],
                AuditLog.action == "patient_guardian.primary_reassigned",
            )
        )
        assert reassigned_audit is not None
        assert reassigned_audit.after_json["is_primary"] is True


def test_p1b_last_active_guardian_of_child_cannot_be_removed(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    child = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS).json()
    g1_id = child["guardians"][0]["id"]
    g2 = client.post(
        f"/api/patients/{child['id']}/guardians",
        json={"name": "Second Guardian", "phone": "9876500077", "relationship_value": "Father", "is_primary": False},
        headers=CSRF_HEADERS,
    ).json()

    assert client.post(
        f"/api/patients/{child['id']}/guardians/{g1_id}/deactivate",
        json={"reason": "Replacing guardian"},
        headers=CSRF_HEADERS,
    ).status_code == 200

    # Even though g1 still exists in DB (inactive), g2 is the last ACTIVE guardian and cannot be removed
    blocked = client.post(
        f"/api/patients/{child['id']}/guardians/{g2['id']}/deactivate",
        json={"reason": "Attempt remove last active guardian"},
        headers=CSRF_HEADERS,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "LAST_GUARDIAN_REQUIRED"


def test_adult_aadhaar_and_invalid_aadhaar_rules(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    ok = client.post("/api/patients", json=_adult_payload(), headers=CSRF_HEADERS)
    assert ok.status_code == 201 and ok.json()["id_number_norm"] == "234567890123"
    bad = client.post(
        "/api/patients",
        json=_adult_payload(phone="9876501111", id_number="12345678901"),
        headers=CSRF_HEADERS,
    )
    assert bad.status_code == 422


def test_adult_without_id_and_no_id_basis_rejected(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    assert (
        client.post(
            "/api/patients",
            json=_adult_payload(id_type_value=None, id_number=None),
            headers=CSRF_HEADERS,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/patients",
            json=_adult_payload(id_type_value=None, id_number=None, no_id_basis="child_with_guardian"),
            headers=CSRF_HEADERS,
        ).status_code
        == 422
    )


def test_passport_uppercased_and_child_rules(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    pas = client.post(
        "/api/patients",
        json=_adult_payload(id_type_value="Passport", id_number="p8899ab"),
        headers=CSRF_HEADERS,
    )
    assert pas.status_code == 201 and pas.json()["id_number_norm"] == "P8899AB"
    assert (
        client.post(
            "/api/patients",
            json=_child_payload(guardians=[]),
            headers=CSRF_HEADERS,
        ).status_code
        == 422
    )
    ch_no_id = client.post("/api/patients", json=_child_payload(), headers=CSRF_HEADERS)
    assert ch_no_id.status_code == 201 and ch_no_id.json()["no_id_basis"] == "child_with_guardian"
    ch_with_id = client.post(
        "/api/patients",
        json=_child_payload(
            full_name="Riya Sen",
            phone="9876500088",
            id_type_value="Aadhaar",
            id_number="776655443322",
        ),
        headers=CSRF_HEADERS,
    )
    assert ch_with_id.status_code == 201 and ch_with_id.json()["id_number_norm"] == "776655443322"
    with Session(engine) as session:
        assert session.get(Patient, ch_no_id.json()["id"]).dedupe_key == "9876500001|aarav sharma|2018-04-10"


def test_phone_normalisation_age_conversion_and_pt_code_sequence(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    r1 = client.post("/api/patients", json=_adult_payload(phone="+91 98765 43210"), headers=CSRF_HEADERS)
    assert r1.status_code == 201
    assert r1.json()["phone"] == "9876543210"
    assert r1.json()["code"] == "PT-000001"
    r2 = client.post(
        "/api/patients",
        json={
            "full_name": "Age Converted",
            "age_years": 32,
            "sex": "female",
            "phone": "9876501234",
            "address_line": "7 Palace Rd",
            "city": "Bengaluru",
            "id_type_value": "Other",
            "id_number": "OTH556677",
        },
        headers=CSRF_HEADERS,
    )
    assert r2.status_code == 201
    assert r2.json()["code"] == "PT-000002"
    assert r2.json()["date_of_birth"].endswith("-01-01")
    assert r2.json()["dob_is_approximate"] is True


def test_audit_patient_registered_single_edit_and_no_qr_token_leak(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    created = client.post("/api/patients", json=_adult_payload(), headers=CSRF_HEADERS).json()
    assert "qr_token" not in json.dumps(created)

    with Session(engine) as session:
        reg = session.scalar(
            select(AuditLog).where(AuditLog.patient_id == created["id"], AuditLog.action == "patient_registered")
        )
        assert reg is not None
        before_cnt = session.scalar(select(func.count(AuditLog.id)))

    upd = client.put(f"/api/patients/{created['id']}", json={"city": "Pune"}, headers=CSRF_HEADERS)
    assert upd.status_code == 200
    assert "qr_token" not in json.dumps(upd.json())

    with Session(engine) as session:
        after_cnt = session.scalar(select(func.count(AuditLog.id)))
        assert after_cnt - before_cnt == 1

    lst = client.get("/api/patients").json()
    assert "qr_token" not in json.dumps(lst)
    det = client.get(f"/api/patients/{created['id']}").json()
    assert "qr_token" not in json.dumps(det)

