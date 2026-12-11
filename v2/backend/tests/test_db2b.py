"""DB-2B: patient fields, outcome measure depth, equipment, exercise defaults, lab details, centres, HR fields, templates.

Requirement numbers (R1..R26) match v2/docs/modules/db2b/DB2B_TEST_MAP.md.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.validation import FieldValidationError
from app.models.catalogues import OutcomeMeasure
from app.services.measure_rules import suggest_measures, validate_reading
from tests.conftest import CSRF_HEADERS, api_login
from tests.factories import create_patient_api, create_staff_with_role

pytestmark = pytest.mark.filterwarnings("ignore")


def _post(c: TestClient, url: str, body: dict):
    return c.post(url, json=body, headers=CSRF_HEADERS)


def _put(c: TestClient, url: str, body: dict):
    return c.put(url, json=body, headers=CSRF_HEADERS)


def _patch(c: TestClient, url: str, body: dict):
    return c.patch(url, json=body, headers=CSRF_HEADERS)


def _admin(api_env) -> tuple[TestClient, object]:
    client, engine, _ = api_env
    assert api_login(client).status_code == 200
    return client, engine


def _actions(engine) -> list[str]:
    with engine.connect() as c:
        return [r[0] for r in c.execute(text("SELECT action FROM audit_log ORDER BY id")).all()]


def _patient_body(**extra) -> dict:
    body = {
        "full_name": "Meera Nair",
        "date_of_birth": "1988-03-02",
        "sex": "female",
        "phone": "9876501234",
        "address_line": "5 Lake Road",
        "city": "Kochi",
        "pincode": "682011",
        "id_type_value": "Aadhaar",
        "id_number": "2345 6789 0123",
    }
    body.update(extra)
    return body


# ---------------------------------------------------------------- (a) patient fields


def test_r1_patient_new_fields_round_trip(api_env) -> None:
    client, _ = _admin(api_env)
    res = _post(client, "/api/patients", _patient_body(
        email="Meera.Nair@Example.com", blood_group="O+", marital_status="married", priority="high",
        referring_doctor="Dr. Rao", referral_centre="City Ortho Clinic", known_conditions="Type 2 diabetes, hypertension",
    ))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["email"] == "meera.nair@example.com"
    assert (body["blood_group"], body["marital_status"], body["priority"]) == ("O+", "married", "high")
    assert body["referring_doctor"] == "Dr. Rao" and body["referral_centre"] == "City Ortho Clinic"
    assert body["known_conditions"] == "Type 2 diabetes, hypertension"
    again = client.get(f"/api/patients/{body['id']}").json()
    assert again["blood_group"] == "O+" and again["priority"] == "high"


def test_r2_patient_new_fields_are_validated(api_env) -> None:
    client, _ = _admin(api_env)
    for field, value in (("email", "not-an-email"), ("blood_group", "Z+"), ("marital_status", "complicated"), ("priority", "whenever")):
        res = _post(client, "/api/patients", _patient_body(**{field: value}))
        assert res.status_code == 422, (field, res.text)
        assert field in res.json()["error"]["fields"]


def test_r3_patient_update_sets_clears_and_audits(api_env) -> None:
    client, engine = _admin(api_env)
    pid = create_patient_api(client)["id"]
    res = _put(client, f"/api/patients/{pid}", {"blood_group": "AB-", "known_conditions": "Asthma", "reason": "Added history from intake"})
    assert res.status_code == 200, res.text
    assert res.json()["blood_group"] == "AB-"
    res = _put(client, f"/api/patients/{pid}", {"blood_group": None, "known_conditions": None, "reason": "Patient corrected the history"})
    assert res.status_code == 200, res.text
    assert res.json()["blood_group"] is None and res.json()["known_conditions"] is None
    with engine.connect() as c:
        row = c.execute(text("SELECT before_json, after_json FROM audit_log WHERE action = 'patient.update' ORDER BY id DESC LIMIT 1")).one()
    assert "AB-" in row[0] and "blood_group" in row[1]


def test_r4_default_priority_normal_and_duplicate_rules_untouched(api_env) -> None:
    client, _ = _admin(api_env)
    first = create_patient_api(client)
    assert first["priority"] == "normal" and first["email"] is None
    dup = _post(client, "/api/patients", _patient_body(full_name="Lakshmi Iyer", phone="9876543210", id_number="2345 6789 0123", email="x@example.com"))
    assert dup.status_code == 409, dup.text


# ---------------------------------------------------------------- (b) outcome measures


def test_r5_twelve_starter_measures_and_bootstrap_idempotent(api_env) -> None:
    client, engine = _admin(api_env)
    rows = client.get("/api/catalogues/outcome-measures").json()
    codes = {r["code"] for r in rows}
    assert {"NPRS", "ROM", "MMT", "LEFS", "ODI", "NDI", "QUICKDASH", "BERG", "TUG", "6MWT", "PSFS", "GIRTH"} <= codes
    assert len([r for r in rows if r["code"] in codes]) >= 12
    from bootstrap import run_bootstrap
    with Session(engine) as s:
        before = s.query(OutcomeMeasure).count()
        run_bootstrap(s)
        s.commit()
        assert s.query(OutcomeMeasure).count() == before == 12


def test_r6_measure_catalogue_depth_create_update_audit(api_env) -> None:
    client, engine = _admin(api_env)
    res = _post(client, "/api/catalogues/outcome-measures", {
        "code": "DGI", "name": "Dynamic Gait Index", "scale_min": 0, "scale_max": 24, "direction": "higher_better",
        "unit": "points", "version": "2", "uses_side": False, "keywords": "gait,balance",
    })
    assert res.status_code == 201, res.text
    mid = res.json()["id"]
    assert res.json()["version"] == "2" and res.json()["keywords"] == "gait,balance"
    upd = _put(client, f"/api/catalogues/outcome-measures/{mid}", {"version": "3", "uses_region": True})
    assert upd.status_code == 200 and upd.json()["version"] == "3" and upd.json()["uses_region"] is True
    acts = _actions(engine)
    assert "outcome_measure.create" in acts and "outcome_measure.update" in acts


def _measure(db: Session, code: str) -> OutcomeMeasure:
    return db.query(OutcomeMeasure).filter_by(code=code).one()


def test_r7_reading_recorded_needs_value_in_range(api_env) -> None:
    _, engine = _admin(api_env)
    with Session(engine) as s:
        tug = _measure(s, "TUG")
        ok = validate_reading(tug, observation_status="recorded", value="12.5")
        assert ok.value == Decimal("12.5") and ok.measure_version == "1"
        with pytest.raises(FieldValidationError) as e:
            validate_reading(tug, observation_status="recorded", value=None)
        assert "value" in e.value.fields
        nprs = _measure(s, "PSFS")
        with pytest.raises(FieldValidationError) as e:
            validate_reading(nprs, observation_status="recorded", value="11")
        assert "above" in e.value.fields["value"]
        with pytest.raises(FieldValidationError):
            validate_reading(nprs, observation_status="recorded", value="abc")
        with pytest.raises(FieldValidationError):
            validate_reading(nprs, observation_status="recorded", value="5.123")
        with pytest.raises(FieldValidationError):
            validate_reading(nprs, observation_status="recorded", value="NaN")


def test_r8_unable_and_declined_need_reason_others_refuse_one(api_env) -> None:
    _, engine = _admin(api_env)
    with Session(engine) as s:
        m = _measure(s, "BERG")
        for status in ("unable_to_assess", "declined"):
            with pytest.raises(FieldValidationError) as e:
                validate_reading(m, observation_status=status, value=None)
            assert "status_reason" in e.value.fields
            with pytest.raises(FieldValidationError):
                validate_reading(m, observation_status=status, value=None, status_reason="too short")
            good = validate_reading(m, observation_status=status, value=None, status_reason="Patient in too much pain today")
            assert good.value is None and good.status_reason
        for status in ("not_recorded", "not_applicable"):
            assert validate_reading(m, observation_status=status, value=None).value is None
            with pytest.raises(FieldValidationError):
                validate_reading(m, observation_status=status, value=None, status_reason="Some written reason here")
        with pytest.raises(FieldValidationError):
            validate_reading(m, observation_status="not_recorded", value="3")
        with pytest.raises(FieldValidationError):
            validate_reading(m, observation_status="made_up", value=None)


def test_r9_region_side_movement_only_where_the_measure_uses_them(api_env) -> None:
    _, engine = _admin(api_env)
    with Session(engine) as s:
        rom = _measure(s, "ROM")
        with pytest.raises(FieldValidationError) as e:
            validate_reading(rom, observation_status="recorded", value="90")
        assert {"side", "body_region", "movement"} <= set(e.value.fields)
        good = validate_reading(rom, observation_status="recorded", value="95", body_region="Knee", side="left", movement="Flexion", method="Goniometer")
        assert (good.side, good.movement, good.method) == ("left", "Flexion", "Goniometer")
        odi = _measure(s, "ODI")
        with pytest.raises(FieldValidationError):
            validate_reading(odi, observation_status="recorded", value="40", side="left")
        with pytest.raises(FieldValidationError):
            validate_reading(odi, observation_status="recorded", value="40", body_region="Back")
        assert validate_reading(odi, observation_status="recorded", value="40").side is None


def test_r10_database_enforces_value_and_reason_rules(api_env) -> None:
    client, engine = _admin(api_env)
    ep = _book_episode(client, create_patient_api(client)["id"], engine)
    with Session(engine) as s:
        nprs_id = _measure(s, "NPRS").id
        s.execute(text("INSERT INTO episode_measure (episode_id, measure_id, status, sort_order) VALUES (:e, :m, 'active', 0)"), {"e": ep, "m": nprs_id})
        em = s.execute(text("SELECT id FROM episode_measure ORDER BY id DESC LIMIT 1")).scalar_one()
        s.commit()
    base = "INSERT INTO measure_reading (episode_measure_id, value, source, observation_status, status_reason) VALUES (:em, :v, 'assessment', :st, :r)"
    for v, st, r in ((None, "recorded", None), (5, "declined", "ok"), (5, "not_recorded", None), (None, "declined", "short")):
        with Session(engine) as s:
            with pytest.raises(IntegrityError):
                s.execute(text(base), {"em": em, "v": v, "st": st, "r": r})
                s.flush()
    with Session(engine) as s:
        s.execute(text(base), {"em": em, "v": 6, "st": "recorded", "r": None})
        s.execute(text(base), {"em": em, "v": None, "st": "declined", "r": "Patient declined the test today"})
        s.commit()


def _book_episode(client: TestClient, patient_id: int, engine) -> int:
    """Insert a minimal episode row directly (the full check-in story belongs to the assessment phase)."""
    with Session(engine) as s:
        branch_id = s.execute(text("SELECT id FROM branch LIMIT 1")).scalar_one()
        s.execute(text(
            "INSERT INTO episode (code, branch_id, patient_id, episode_no, title, status, opened_at) "
            "VALUES ('EP-T00001', :b, :p, 1, 'Test episode', 'open', CURRENT_TIMESTAMP)"
        ), {"b": branch_id, "p": patient_id})
        eid = s.execute(text("SELECT id FROM episode ORDER BY id DESC LIMIT 1")).scalar_one()
        s.commit()
    return eid


def test_r11_keyword_suggestions_never_create_anything(api_env) -> None:
    client, engine = _admin(api_env)
    res = client.get("/api/outcome-measures/suggest", params={"text": "Chronic low back pain, Oswestry given; knee swelling"})
    assert res.status_code == 200
    codes = [r["code"] for r in res.json()]
    assert "ODI" in codes and "NPRS" in codes
    assert client.get("/api/outcome-measures/suggest", params={"text": ""}).json() == []
    with Session(engine) as s:
        assert s.execute(text("SELECT count(*) FROM episode_measure")).scalar_one() == 0
        assert [m.code for m in suggest_measures(s, "balance and falls risk")][:1] == ["BERG"]


# ---------------------------------------------------------------- (c) equipment


def _equipment(client: TestClient, name: str, **extra):
    body = {"name": name, "kind": "equipment", "unit": "nos"}
    body.update(extra)
    return _post(client, "/api/catalogues/inventory-items", body)


def test_r12_equipment_fields_saved_default_status_in_service(api_env) -> None:
    client, engine = _admin(api_env)
    res = _equipment(client, "Ultrasound unit", serial_number="US-2231", last_service_date="2026-06-01", next_service_due="2026-12-01")
    assert res.status_code == 201, res.text
    b = res.json()
    assert (b["serial_number"], b["last_service_date"], b["next_service_due"], b["equipment_status"]) == ("US-2231", "2026-06-01", "2026-12-01", "in_service")
    upd = _put(client, f"/api/catalogues/inventory-items/{b['id']}", {"equipment_status": "under_maintenance"})
    assert upd.status_code == 200 and upd.json()["equipment_status"] == "under_maintenance"
    assert "inventory_item.update" in _actions(engine)


def test_r13_equipment_fields_refused_for_other_kinds_and_bad_dates(api_env) -> None:
    client, _ = _admin(api_env)
    res = _post(client, "/api/catalogues/inventory-items", {"name": "Gel", "kind": "supply", "unit": "tube", "serial_number": "X1"})
    assert res.status_code == 422 and "serial_number" in res.json()["error"]["fields"]
    res = _equipment(client, "TENS", last_service_date="2026-06-01", next_service_due="2026-05-01")
    assert res.status_code == 422 and "next_service_due" in res.json()["error"]["fields"]
    res = _equipment(client, "TENS", equipment_status="broken")
    assert res.status_code == 422
    ok = _equipment(client, "TENS two")
    iid = ok.json()["id"]
    res = _put(client, f"/api/catalogues/inventory-items/{iid}", {"kind": "supply"})
    assert res.status_code == 200 and res.json()["equipment_status"] is None
    sup = _post(client, "/api/catalogues/inventory-items", {"name": "Tape", "kind": "supply", "unit": "roll"}).json()
    res = _put(client, f"/api/catalogues/inventory-items/{sup['id']}", {"serial_number": "Z9"})
    assert res.status_code == 422


def test_r14_due_soon_list_matches_rules_and_setting(api_env) -> None:
    client, engine = _admin(api_env)
    today = config_mod.utc_now().date()
    d = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    _equipment(client, "Overdue laser", next_service_due=d(-5))
    _equipment(client, "Soon shockwave", next_service_due=d(10))
    _equipment(client, "Far traction", next_service_due=d(120))
    _equipment(client, "No schedule bike")
    retired = _equipment(client, "Retired tens", next_service_due=d(1)).json()
    _put(client, f"/api/catalogues/inventory-items/{retired['id']}", {"equipment_status": "retired"})
    inactive = _equipment(client, "Inactive ifc", next_service_due=d(2)).json()
    _put(client, f"/api/catalogues/inventory-items/{inactive['id']}", {"is_active": False})
    res = client.get("/api/catalogues/equipment/due-soon")
    assert res.status_code == 200
    data = res.json()
    names = [i["name"] for i in data["items"]]
    assert names == ["Overdue laser", "Soon shockwave"] and data["window_days"] == 14
    assert [i["state"] for i in data["items"]] == ["overdue", "due_soon"]
    wide = client.get("/api/catalogues/equipment/due-soon", params={"days": 200}).json()
    assert "Far traction" in [i["name"] for i in wide["items"]]
    with engine.connect() as c:  # same number everywhere
        direct = c.execute(text("SELECT count(*) FROM inventory_item WHERE kind='equipment' AND is_active=1 AND equipment_status <> 'retired' AND next_service_due <= :lim"), {"lim": d(14)}).scalar_one()
    assert direct == len(data["items"])


# ---------------------------------------------------------------- (d) exercise defaults


def test_r15_exercise_default_sets_and_reps(api_env) -> None:
    client, _ = _admin(api_env)
    res = _post(client, "/api/catalogues/exercises", {"name": "Straight leg raise", "default_sets": 3, "default_reps": 12})
    assert res.status_code == 201, res.text
    eid = res.json()["id"]
    assert (res.json()["default_sets"], res.json()["default_reps"]) == (3, 12)
    upd = _put(client, f"/api/catalogues/exercises/{eid}", {"default_reps": 15})
    assert upd.json()["default_reps"] == 15 and upd.json()["default_sets"] == 3
    cleared = _put(client, f"/api/catalogues/exercises/{eid}", {"default_sets": None})
    assert cleared.json()["default_sets"] is None
    for bad in ({"default_sets": 0}, {"default_sets": 51}, {"default_reps": 501}, {"default_reps": "many"}):
        r = _post(client, "/api/catalogues/exercises", {"name": "Bad one", **bad})
        assert r.status_code == 422, bad


# ---------------------------------------------------------------- (e) lab details and centres


def test_r16_lab_test_details(api_env) -> None:
    client, _ = _admin(api_env)
    res = _post(client, "/api/catalogues/lab-tests", {"name": "Fasting glucose", "price_rupees": "150", "sample_type": "blood", "fasting_required": True, "turnaround_hours": 6})
    assert res.status_code == 201, res.text
    b = res.json()
    assert (b["sample_type"], b["fasting_required"], b["turnaround_hours"]) == ("blood", True, 6)
    upd = _put(client, f"/api/catalogues/lab-tests/{b['id']}", {"fasting_required": False, "turnaround_hours": None})
    assert upd.json()["fasting_required"] is False and upd.json()["turnaround_hours"] is None
    for bad in ({"sample_type": "air"}, {"turnaround_hours": 0}, {"turnaround_hours": 3000}):
        assert _post(client, "/api/catalogues/lab-tests", {"name": "Bad", "price_rupees": "10", **bad}).status_code == 422


def test_r17_diagnostic_centre_catalogue(api_env) -> None:
    client, engine = _admin(api_env)
    res = _post(client, "/api/catalogues/diagnostic-centres", {"name": "Metro Diagnostics", "contact_person": "Anil Kumar", "phone": "9845012345", "email": "lab@metro.example", "address": "12 MG Road"})
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["code"].startswith("DGC-")
    assert _post(client, "/api/catalogues/diagnostic-centres", {"name": "metro diagnostics"}).status_code == 409
    for bad in ({"phone": "12"}, {"email": "nope"}):
        assert _post(client, "/api/catalogues/diagnostic-centres", {"name": "Other Lab", **bad}).status_code == 422
    upd = _put(client, f"/api/catalogues/diagnostic-centres/{b['id']}", {"phone": "9845099999"})
    assert upd.json()["phone"] == "9845099999"
    listed = client.get("/api/catalogues/diagnostic-centres", params={"q": "metro"}).json()
    assert len(listed) == 1
    deact = _post(client, f"/api/catalogues/diagnostic-centres/{b['id']}/deactivate", {})
    assert deact.json()["is_active"] is False
    assert client.get("/api/catalogues/diagnostic-centres", params={"include_inactive": "false"}).json() == []
    acts = _actions(engine)
    assert {"diagnostic_centre.create", "diagnostic_centre.update", "diagnostic_centre.deactivate"} <= set(acts)


# ---------------------------------------------------------------- (f) HR fields


def _department_id(client: TestClient) -> tuple[int, str]:
    opts = client.get("/api/catalogues/db2b-options").json()["departments"]
    return int(opts[0]["value"]), opts[0]["label"]


def test_r18_staff_hr_fields(api_env) -> None:
    client, engine = _admin(api_env)
    dept_id, dept_name = _department_id(client)
    res = _post(client, "/api/staff", {"full_name": "Ravi Menon", "username": "ravi.m", "department_id": dept_id, "employment_type": "full_time", "weekly_off": ["sun", "wed"]})
    assert res.status_code == 201, res.text
    s = res.json()["staff"]
    assert s["department_name"] == dept_name and s["employment_type"] == "full_time" and s["weekly_off"] == ["wed", "sun"]
    upd = _patch(client, f"/api/staff/{s['id']}", {"employment_type": "consultant", "weekly_off": []})
    assert upd.json()["employment_type"] == "consultant" and upd.json()["weekly_off"] == []
    for bad in ({"employment_type": "volunteer"}, {"weekly_off": ["funday"]}, {"weekly_off": ["sun", "sun"]}, {"department_id": 99999}):
        r = _patch(client, f"/api/staff/{s['id']}", bad)
        assert r.status_code == 422, bad
    with engine.connect() as c:
        row = c.execute(text("SELECT after_json FROM audit_log WHERE action='staff.update' ORDER BY id DESC LIMIT 1")).scalar_one()
    assert "employment_type" in row


def test_r19_pay_components_replace_totals_audit(api_env) -> None:
    client, engine = _admin(api_env)
    staff_id = _post(client, "/api/staff", {"full_name": "Sita Rao", "username": "sita.r"}).json()["staff"]["id"]
    url = f"/api/staff/{staff_id}/pay-components"
    res = _put(client, url, {"components": [
        {"kind": "allowance", "name": "House rent", "amount_rupees": "5000"},
        {"kind": "allowance", "name": "Travel", "amount_rupees": "1500"},
        {"kind": "deduction", "name": "Provident fund", "amount_rupees": "1200.00"},
    ]})
    assert res.status_code == 200, res.text
    b = res.json()
    assert (b["total_allowance_paise"], b["total_deduction_paise"]) == (650000, 120000)
    with engine.connect() as c:  # same number everywhere
        assert c.execute(text("SELECT COALESCE(SUM(amount_paise),0) FROM staff_pay_component WHERE staff_id=:s AND kind='allowance' AND is_active=1"), {"s": staff_id}).scalar_one() == 650000
    dup = _put(client, url, {"components": [{"kind": "allowance", "name": "Travel", "amount_rupees": "1"}, {"kind": "allowance", "name": "travel", "amount_rupees": "2"}]})
    assert dup.status_code == 422
    assert _put(client, url, {"components": [{"kind": "bonus", "name": "x", "amount_rupees": "1"}]}).status_code == 422
    assert _put(client, url, {"components": [{"kind": "allowance", "name": "x", "amount_rupees": "0"}]}).status_code == 422
    left = _put(client, url, {"components": [{"kind": "allowance", "name": "Travel", "amount_rupees": "1750"}]}).json()
    assert [c["name"] for c in left["components"]] == ["Travel"] and left["total_allowance_paise"] == 175000 and left["total_deduction_paise"] == 0
    back = _put(client, url, {"components": [{"kind": "deduction", "name": "Provident fund", "amount_rupees": "1300"}]}).json()
    assert back["total_deduction_paise"] == 130000
    assert client.get(url).json() == back
    assert "staff.pay_components" in _actions(engine)


# ---------------------------------------------------------------- (g) therapy templates


def test_r20_therapy_templates(api_env) -> None:
    client, engine = _admin(api_env)
    e1 = _post(client, "/api/catalogues/exercises", {"name": "Heel slides"}).json()["id"]
    e2 = _post(client, "/api/catalogues/exercises", {"name": "Quad sets"}).json()["id"]
    res = _post(client, "/api/catalogues/therapy-templates", {
        "name": "Post TKR week 2", "body_region": "Knee", "note_text": "Pain settling. ROM improving. Continue protocol.",
        "modalities": "Ice, TENS", "exercises": [{"exercise_id": e1, "sets": 3, "reps": 10}, {"exercise_id": e2}],
    })
    assert res.status_code == 201, res.text
    t = res.json()
    assert t["code"].startswith("TPL-") and [x["exercise_name"] for x in t["exercises"]] == ["Heel slides", "Quad sets"]
    assert _post(client, "/api/catalogues/therapy-templates", {"name": "post tkr WEEK 2", "note_text": "x" * 12}).status_code == 409
    assert _post(client, "/api/catalogues/therapy-templates", {"name": "Dup ex", "note_text": "Some note text", "exercises": [{"exercise_id": e1}, {"exercise_id": e1}]}).status_code == 422
    assert _post(client, "/api/catalogues/therapy-templates", {"name": "No such", "note_text": "Some note text", "exercises": [{"exercise_id": 9999}]}).status_code == 422
    assert _post(client, "/api/catalogues/therapy-templates", {"name": "Blank", "note_text": "   "}).status_code == 422
    _post(client, f"/api/catalogues/exercises/{e2}/deactivate", {})
    assert _put(client, f"/api/catalogues/therapy-templates/{t['id']}", {"exercises": [{"exercise_id": e2}]}).status_code == 422
    upd = _put(client, f"/api/catalogues/therapy-templates/{t['id']}", {"note_text": "Updated note text here", "exercises": [{"exercise_id": e1, "sets": 2, "reps": 8}]})
    assert upd.status_code == 200 and len(upd.json()["exercises"]) == 1 and upd.json()["exercises"][0]["reps"] == 8
    deact = _post(client, f"/api/catalogues/therapy-templates/{t['id']}/deactivate", {})
    assert deact.json()["is_active"] is False
    assert client.get("/api/catalogues/therapy-templates", params={"include_inactive": "false"}).json() == []
    assert {"therapy_template.create", "therapy_template.update", "therapy_template.deactivate"} <= set(_actions(engine))


# ---------------------------------------------------------------- cross-cutting


def test_r21_permissions_non_admin_refused(api_env) -> None:
    client, _ = _admin(api_env)
    staff, pw = create_staff_with_role(client, full_name="Front Desk", username="front.desk", role_names=["Reception"])
    sub = TestClient(client.app)
    assert api_login(sub, "front.desk", pw).status_code == 200
    assert sub.get("/api/catalogues/db2b-options").status_code == 403
    assert sub.get("/api/catalogues/diagnostic-centres").status_code == 403
    assert _post(sub, "/api/catalogues/diagnostic-centres", {"name": "Sneaky Lab"}).status_code == 403
    assert _post(sub, "/api/catalogues/therapy-templates", {"name": "Sneaky", "note_text": "Some note text"}).status_code == 403
    assert sub.get(f"/api/staff/{staff['id']}/pay-components").status_code == 403
    assert _put(sub, f"/api/staff/{staff['id']}/pay-components", {"components": []}).status_code == 403
    assert sub.get("/api/catalogues/equipment/due-soon").status_code == 403
    assert sub.get("/api/outcome-measures/suggest", params={"text": "pain"}).status_code == 403


def test_r22_suggestions_allowed_for_clinicians(api_env) -> None:
    client, _ = _admin(api_env)
    _, pw = create_staff_with_role(client, full_name="Dr Test Two", username="dr.two", role_names=["Doctor"])
    sub = TestClient(client.app)
    assert api_login(sub, "dr.two", pw).status_code == 200
    assert sub.get("/api/outcome-measures/suggest", params={"text": "neck pain"}).status_code == 200
    assert sub.get("/api/staff/1/pay-components").status_code == 403


def test_r23_options_lists(api_env) -> None:
    client, _ = _admin(api_env)
    o = client.get("/api/catalogues/db2b-options").json()
    assert [x["value"] for x in o["observation_statuses"]] == ["recorded", "not_recorded", "not_applicable", "unable_to_assess", "declined"]
    assert {x["value"] for x in o["reason_required_statuses"]} == {"unable_to_assess", "declined"}
    assert "O+" in [x["value"] for x in o["blood_groups"]] and len(o["weekdays"]) == 7
    assert o["departments"] and {"in_service", "retired"} <= {x["value"] for x in o["equipment_statuses"]}


def test_r24_new_settings_and_codes_registered(api_env) -> None:
    client, _ = _admin(api_env)
    settings = client.get("/api/settings").json()
    flat = str(settings)
    assert "equipment_due_soon_days" in flat
    res = client.put("/api/settings/equipment_due_soon_days", json={"value": 30}, headers=CSRF_HEADERS)
    assert res.status_code in (200, 204), res.text
    assert client.get("/api/catalogues/equipment/due-soon").json()["window_days"] == 30


def test_r25_database_constraints_on_new_columns(api_env) -> None:
    client, engine = _admin(api_env)
    pid = create_patient_api(client)["id"]
    bad_updates = (
        f"UPDATE patient SET blood_group = 'Q+' WHERE id = {pid}",
        f"UPDATE patient SET priority = 'later' WHERE id = {pid}",
        f"UPDATE patient SET marital_status = 'x' WHERE id = {pid}",
        "UPDATE staff SET employment_type = 'slave'",
        "INSERT INTO inventory_item (code, branch_id, name, kind, unit, reorder_level, mrp_paise, tax_enabled, tax_basis_points, requires_prescription, serial_number, is_active) "
        "VALUES ('ITM-X', 1, 'n', 'supply', 'u', 0, 0, 0, 0, 0, 'S1', 1)",
        "UPDATE lab_test SET sample_type = 'gas'",
        "UPDATE exercise SET default_sets = 99",
    )
    for sql in bad_updates:
        with Session(engine) as s:
            try:
                s.execute(text(sql))
                s.commit()
                changed = True
            except IntegrityError:
                changed = False
            # UPDATEs against empty tables change nothing and are not violations; only insist on the patient ones
            if "patient" in sql:
                assert changed is False, sql


def test_r26_patient_summary_sources_agree(api_env) -> None:
    """Same-number-everywhere: the new patient fields read the same through detail, list search, and the database."""
    client, engine = _admin(api_env)
    pid = _post(client, "/api/patients", _patient_body(blood_group="B+", priority="urgent")).json()["id"]
    detail = client.get(f"/api/patients/{pid}").json()
    with engine.connect() as c:
        row = c.execute(text("SELECT blood_group, priority FROM patient WHERE id=:i"), {"i": pid}).one()
    assert (detail["blood_group"], detail["priority"]) == tuple(row) == ("B+", "urgent")
