"""T-1 test top-up for server API and frontend validate.js input validation rules."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.validation import MAX_REQUEST_BODY_BYTES
from app.models.care_plan import Followup
from app.models.clinical import Episode, EpisodeClinician
from app.models.enums import EpisodeStatus, FollowupStatus
from app.models.foundation import AuditLog, Branch
from tests.conftest import CSRF_HEADERS, V2_DIR, api_login
from tests.test_c1_fix import _create_patient, _create_staff, _freeze_utc, _set_working_hours

IST = ZoneInfo("Asia/Kolkata")


def _run_validate_js(client: TestClient, body_js: str) -> None:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed; skipping validate.js checks.")
    cat_json = client.get("/api/validation-rules").json()
    validate_js_url = (V2_DIR / "frontend" / "js" / "validate.js").resolve().as_uri()
    script = (
        f'import {{ setValidationCatalogue, applyRuleAttributes, validateControl, validateValueAgainstRule }} from {json.dumps(validate_js_url)};\n'
        'import assert from "node:assert/strict";\n'
        f"setValidationCatalogue({json.dumps(cat_json)});\n"
        + body_js
    )
    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"validate.js check failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}"


def test_t1_phone_person_valid_prefixes_and_start_digits_api(api_env) -> None:
    """API accepts 10-digit mobiles starting 6 to 9 and normalizes +91, 91, and 0 prefixes with spaces."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    cases = [
        ("Start Six", "6876543210", "6876543210", "2345 6789 3001"),
        ("Start Seven", "7876543210", "7876543210", "2345 6789 3002"),
        ("Start Eight", "8876543210", "8876543210", "2345 6789 3003"),
        ("Start Nine", "9876543210", "9876543210", "2345 6789 3004"),
        ("Plus NineOne Spaced", "+91 98765 43211", "9876543211", "2345 6789 3005"),
        ("Prefix NineOne Spaced", "91 98765 43212", "9876543212", "2345 6789 3006"),
        ("Prefix Zero Spaced", "0 98765 43213", "9876543213", "2345 6789 3007"),
    ]
    for name, raw_phone, expected_norm, aadhaar in cases:
        res = client.post(
            "/api/patients",
            json={
                "full_name": name,
                "date_of_birth": "1990-05-14",
                "sex": "female",
                "phone": raw_phone,
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": "560025",
                "id_type_value": "Aadhaar",
                "id_number": aadhaar,
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 201, f"{raw_phone}: {res.text}"
        assert res.json()["phone"] == expected_norm


def test_t1_phone_person_invalid_lengths_prefixes_symbols_api(api_env) -> None:
    """API refuses 9 digits, 11 digits, starts 1 to 5, letters, hyphens, and brackets with 422 and zero audit rows."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    with Session(engine) as s:
        audit_before = int(s.scalar(select(func.count(AuditLog.id))) or 0)

    bad_phones = [
        "987654321",        # 9 digits
        "98765432101",      # 11 digits (not starting with 0)
        "1876543210",       # starts 1
        "2876543210",       # starts 2
        "3876543210",       # starts 3
        "4876543210",       # starts 4
        "5876543210",       # starts 5
        "98765abc10",       # letters
        "98765-43210",      # hyphen
        "(987)6543210",     # brackets
        "(98765) 43210",    # brackets + space
    ]
    for idx, bad_phone in enumerate(bad_phones):
        res = client.post(
            "/api/patients",
            json={
                "full_name": f"Bad Phone {chr(65 + idx)}",
                "date_of_birth": "1990-05-14",
                "sex": "male",
                "phone": bad_phone,
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": "560025",
                "id_type_value": "Aadhaar",
                "id_number": f"2345 6789 31{idx:02d}",
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422, f"Expected 422 for {bad_phone!r}, got {res.status_code}: {res.text}"
        err = res.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert "phone" in err["fields"]

    with Session(engine) as s:
        assert int(s.scalar(select(func.count(AuditLog.id))) or 0) == audit_before


def test_t1_phone_person_frontend_validate_js_equivalence(api_env) -> None:
    """Frontend validate.js matches phone_person rules: 6-9 accepted, prefixes stripped on paste, 9/11/1-5/letters/hyphens/brackets refused."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    js_checks = """
for (const good of ["6876543210", "7876543210", "8876543210", "9876543210"]) {
  assert.equal(validateValueAgainstRule(good, "phone_person", { required: true }), null, good);
}
for (const bad of [
  "987654321",
  "98765432101",
  "1876543210",
  "2876543210",
  "3876543210",
  "4876543210",
  "5876543210",
  "98765abc10",
  "98765-43210",
  "(987)6543210",
  "(98765) 43210",
  "+91 98765 43210",
]) {
  assert.notEqual(validateValueAgainstRule(bad, "phone_person", { required: true }), null, "Expected refusal for " + bad);
}

// Paste normalization for +91, 91, and 0 with spaces
function makeCtrl() {
  const listeners = {};
  const errNode = { textContent: "", classList: { add() {}, remove() {}, contains() { return true; } } };
  return {
    tagName: "INPUT", type: "text", value: "", required: true, disabled: false, maxLength: -1,
    inputMode: "", selectionStart: 0, selectionEnd: 0, dataset: {},
    classList: { add() {}, remove() {}, contains() { return false; } },
    setAttribute() {}, removeAttribute() {}, closest() { return null; }, nextElementSibling: errNode,
    addEventListener(ev, fn) { (listeners[ev] ||= []).push(fn); },
    setRangeText(txt) { this.value = txt; },
    emit(ev, extra = {}) { for (const fn of (listeners[ev] || [])) fn({ preventDefault() {}, ...extra }); },
  };
}
const c = makeCtrl();
applyRuleAttributes(c, "phone_person", { required: true });
for (const pasted of ["+91 98765 43210", "91 98765 43210", "0 98765 43210"]) {
  c.emit("paste", { clipboardData: { getData: () => pasted } });
  assert.equal(c.value, "9876543210", pasted);
  assert.equal(validateControl(c), true, pasted);
}
"""
    _run_validate_js(client, js_checks)


def test_t1_aadhaar_rules_and_plus91_prefix_refused_api_and_js(api_env) -> None:
    """Aadhaar: 12 digits starting 2-9 accepted; 11/13 digits, 0/1 start, letters, and +91 prefix refused in API and validate.js."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Valid boundaries: starting with 2 and 9
    for idx, good in enumerate(("200012345678", "900012345678"), start=1):
        res = client.post(
            "/api/patients",
            json={
                "full_name": f"Good Aadhaar {chr(64 + idx)}",
                "date_of_birth": "1990-05-14",
                "sex": "female",
                "phone": f"987651300{idx}",
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": "560025",
                "id_type_value": "Aadhaar",
                "id_number": good,
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 201, f"{good}: {res.text}"

    bad_aadhaars = [
        "23456789012",      # 11 digits
        "2345678901234",    # 13 digits
        "034567890123",     # first digit 0
        "134567890123",     # first digit 1
        "23456789012a",     # letters
        "+91 234567890123", # +91 prefix
        "+912345678901",    # +91 prefix making 12 chars
        "+91 2345678901",   # +91 + 10 digits
    ]
    for idx, bad in enumerate(bad_aadhaars):
        res = client.post(
            "/api/patients",
            json={
                "full_name": f"Bad Aadhaar {chr(65 + idx)}",
                "date_of_birth": "1990-05-14",
                "sex": "male",
                "phone": f"98765131{idx:02d}",
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": "560025",
                "id_type_value": "Aadhaar",
                "id_number": bad,
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422, f"Expected 422 for Aadhaar {bad!r}: {res.text}"
        assert "id_number" in res.json()["error"]["fields"]

    _run_validate_js(
        client,
        """
for (const good of ["200012345678", "900012345678"]) {
  assert.equal(validateValueAgainstRule(good, "aadhaar", { required: true }), null, good);
}
for (const bad of [
  "23456789012",
  "2345678901234",
  "034567890123",
  "134567890123",
  "23456789012a",
  "+91 234567890123",
  "+912345678901",
  "+91 2345678901",
]) {
  assert.notEqual(validateValueAgainstRule(bad, "aadhaar", { required: true }), null, "Expected refusal for " + bad);
}
""",
    )


def test_t1_pincode_rules_api_and_validate_js(api_env) -> None:
    """Pincode: 6 digits starting 1-9 accepted; 5/7 digits, leading 0, letters, and spaces refused in API and validate.js."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    for idx, good in enumerate(("110001", "999999"), start=1):
        res = client.post(
            "/api/patients",
            json={
                "full_name": f"Good Pin {chr(64 + idx)}",
                "date_of_birth": "1990-05-14",
                "sex": "female",
                "phone": f"987651400{idx}",
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": good,
                "id_type_value": "Aadhaar",
                "id_number": f"2345 6789 400{idx}",
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 201, res.text

    for idx, bad in enumerate(("060001", "56001", "5600012", "56000a", "560 001")):
        res = client.post(
            "/api/patients",
            json={
                "full_name": f"Bad Pin {chr(65 + idx)}",
                "date_of_birth": "1990-05-14",
                "sex": "male",
                "phone": f"98765141{idx:02d}",
                "address_line": "14 Residency Road",
                "city": "Bengaluru",
                "pincode": bad,
                "id_type_value": "Aadhaar",
                "id_number": f"2345 6789 41{idx:02d}",
            },
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422, f"Expected 422 for pincode {bad!r}"
        assert "pincode" in res.json()["error"]["fields"]

    _run_validate_js(
        client,
        """
for (const good of ["110001", "999999"]) {
  assert.equal(validateValueAgainstRule(good, "pincode", { required: true }), null, good);
}
for (const bad of ["060001", "56001", "5600012", "56000a", "560 001"]) {
  assert.notEqual(validateValueAgainstRule(bad, "pincode", { required: true }), null, bad);
}
""",
    )


def test_t1_phone_org_landline_8_to_12_digits_api_and_validate_js(api_env) -> None:
    """Organisation phone accepts 8 to 12 digit landlines and refuses <8, >12, hyphens, and letters in API and validate.js."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    for idx, (good, expected) in enumerate(
        [("23456789", "23456789"), ("08012345", "08012345"), ("080 2345 6789", "08023456789"), ("012423456789", "012423456789")],
        start=1,
    ):
        res = client.post(
            "/api/catalogues/suppliers",
            json={"name": f"Landline Sup {idx}", "phone": good},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 201, f"{good}: {res.text}"
        assert res.json()["phone"] == expected

    for idx, bad in enumerate(("1234567", "0123456789012", "080-23456789", "0802345abcd", "00000000")):
        res = client.post(
            "/api/catalogues/suppliers",
            json={"name": f"Bad Sup {idx}", "phone": bad},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422, f"Expected 422 for org phone {bad!r}: {res.text}"
        assert "phone" in res.json()["error"]["fields"]

    _run_validate_js(
        client,
        """
for (const good of ["23456789", "08012345", "08023456789", "012423456789"]) {
  assert.equal(validateValueAgainstRule(good, "phone_org", { required: true }), null, good);
}
for (const bad of ["1234567", "0123456789012", "080-23456789", "0802345abcd", "00000000"]) {
  assert.notEqual(validateValueAgainstRule(bad, "phone_org", { required: true }), null, bad);
}
""",
    )


def test_t1_centre_hours_edge_bounds_api(api_env) -> None:
    """Centre hours accepts 00:00 to 23:59 and closed days; refuses 24:00, invalid HH:MM, and inverted open/close."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    ch = next(s["value"] for s in client.get("/api/settings").json() if s["key"] == "centre_hours")
    ok = client.put(
        "/api/settings/centre_hours",
        json={"value": {**ch, "monday": {"open": "00:00", "close": "23:59"}, "sunday": {"open": None, "close": None}}},
        headers=CSRF_HEADERS,
    )
    assert ok.status_code == 200, ok.text

    for bad_day, field in [
        ({"open": "00:00", "close": "24:00"}, "value.monday.close"),
        ({"open": "08:00:00", "close": "17:00"}, "value.monday.open"),
        ({"open": "-09:00", "close": "17:00"}, "value.monday.open"),
        ({"open": "18:00", "close": "08:00"}, "value.monday.close"),
    ]:
        res = client.put(
            "/api/settings/centre_hours",
            json={"value": {**ch, "monday": bad_day}},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 422
        assert field in res.json()["error"]["fields"]


def test_t1_calendar_reasons_exact_bounds_9_10_500_501(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """9 and 501 char reasons are refused (422), while 10 and 500 char reasons are accepted across cancel, no-show, reschedule, and reassign."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc1, _ = _create_staff(client, full_name="Dr. Bounds One", username="dr_bnd1", role_names=["Doctor"])
    doc2, _ = _create_staff(client, full_name="Dr. Bounds Two", username="dr_bnd2", role_names=["Doctor"])
    for d in (doc1, doc2):
        _set_working_hours(
            client,
            d["id"],
            [
                {"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
                {"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"},
            ],
        )

    pts = [
        _create_patient(client, full_name=f"Bound Pt {chr(64 + i)}", phone=f"987651500{i}", aadhaar=f"2345 6789 500{i}")
        for i in range(1, 7)
    ]

    r9 = "123456789"
    r10 = "1234567890"
    r500 = ("Valid calendar reason. " * 25)[:500]
    r501 = ("Valid calendar reason. " * 26)[:501]
    assert len(r9) == 9 and len(r10) == 10 and len(r500) == 500 and len(r501) == 501

    # 1. Reschedule: 9 & 501 refused, 10 & 500 accepted
    a_rs = client.post("/api/appointments", json={"patient_id": pts[0]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "10:00"}, headers=CSRF_HEADERS).json()
    for bad in (r9, r501):
        res = client.post(f"/api/appointments/{a_rs['id']}/reschedule", json={"date": tue.isoformat(), "start_time": "11:00", "reason": bad}, headers=CSRF_HEADERS)
        assert res.status_code == 422 and "reason" in res.json()["error"]["fields"]
    assert client.post(f"/api/appointments/{a_rs['id']}/reschedule", json={"date": tue.isoformat(), "start_time": "11:00", "reason": r10}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/appointments/{a_rs['id']}/reschedule", json={"date": tue.isoformat(), "start_time": "12:00", "reason": r500}, headers=CSRF_HEADERS).status_code == 200

    # 2. Cancel: 9 & 501 refused, 10 & 500 accepted (on two booked appointments)
    a_c1 = client.post("/api/appointments", json={"patient_id": pts[1]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "14:00"}, headers=CSRF_HEADERS).json()
    a_c2 = client.post("/api/appointments", json={"patient_id": pts[2]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": tue.isoformat(), "start_time": "15:00"}, headers=CSRF_HEADERS).json()
    for bad in (r9, r501):
        res = client.post(f"/api/appointments/{a_c1['id']}/cancel", json={"reason": bad}, headers=CSRF_HEADERS)
        assert res.status_code == 422 and "reason" in res.json()["error"]["fields"]
    assert client.post(f"/api/appointments/{a_c1['id']}/cancel", json={"reason": r10}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/appointments/{a_c2['id']}/cancel", json={"reason": r500}, headers=CSRF_HEADERS).status_code == 200

    # 3. No-show: 9 & 501 refused, 10 & 500 accepted (after start time)
    a_n1 = client.post("/api/appointments", json={"patient_id": pts[3]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "09:00"}, headers=CSRF_HEADERS).json()
    a_n2 = client.post("/api/appointments", json={"patient_id": pts[4]["id"], "kind": "assessment", "staff_id": doc1["id"], "date": mon.isoformat(), "start_time": "10:00"}, headers=CSRF_HEADERS).json()
    _freeze_utc(monkeypatch, datetime.combine(mon, time(10, 30), tzinfo=IST).astimezone(timezone.utc))
    for bad in (r9, r501):
        res = client.post(f"/api/appointments/{a_n1['id']}/no-show", json={"reason": bad}, headers=CSRF_HEADERS)
        assert res.status_code == 422 and "reason" in res.json()["error"]["fields"]
    assert client.post(f"/api/appointments/{a_n1['id']}/no-show", json={"reason": r10}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/appointments/{a_n2['id']}/no-show", json={"reason": r500}, headers=CSRF_HEADERS).status_code == 200

    # 4. Reassign: 9 & 501 refused, 10 & 500 accepted
    with Session(engine) as s:
        branch = s.scalar(select(Branch).limit(1))
        assert branch is not None
        from app.db.codes import CODE_PREFIXES, next_code

        ep = Episode(
            code=next_code(s, CODE_PREFIXES["episode"]),
            branch_id=branch.id,
            patient_id=pts[5]["id"],
            episode_no=1,
            title="Reason Ep",
            status=EpisodeStatus.OPEN.value,
            opened_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc),
        )
        s.add(ep)
        s.flush()
        s.add(EpisodeClinician(episode_id=ep.id, staff_id=doc1["id"], role="owner_doctor", from_at=datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc)))
        s.commit()
        ep_id = ep.id

    for bad in (r9, r501):
        res = client.post(f"/api/episodes/{ep_id}/reassign", json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": bad}, headers=CSRF_HEADERS)
        assert res.status_code == 422 and "reason" in res.json()["error"]["fields"]
    assert client.post(f"/api/episodes/{ep_id}/reassign", json={"role": "owner_doctor", "new_staff_id": doc2["id"], "reason": r10}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/episodes/{ep_id}/reassign", json={"role": "owner_doctor", "new_staff_id": doc1["id"], "reason": r500}, headers=CSRF_HEADERS).status_code == 200


def test_t1_calendar_strict_request_model_rejects_unknown_fields(api_env) -> None:
    """Every calendar, followup, working-hours, and leave POST/PUT endpoint rejects unknown extra fields with 422 VALIDATION_ERROR."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    with Session(engine) as s:
        audit_before = int(s.scalar(select(func.count(AuditLog.id))) or 0)

    calls = [
        ("POST", "/api/appointments", {"patient_id": 1, "kind": "assessment", "staff_id": 1, "date": "2026-06-08", "start_time": "10:00", "extra_field": 1}),
        ("POST", "/api/appointments/1/reschedule", {"date": "2026-06-08", "start_time": "11:00", "reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/appointments/1/cancel", {"reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/appointments/1/no-show", {"reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/appointments/1/check-in", {"extra_field": 1}),
        ("POST", "/api/episodes/1/reassign", {"role": "owner_doctor", "new_staff_id": 1, "reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/episodes/1/reassign", {"role": "owner_doctor", "new_staff_id": 1, "reason": "Valid ten plus reason", "appointments": [{"appointment_id": 1, "action": "keep", "extra_nested": True}]}),
        ("PUT", "/api/staff/1/working-hours", {"rows": [], "extra_field": 1}),
        ("PUT", "/api/staff/1/working-hours", {"rows": [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01", "extra_row": 1}]}),
        ("POST", "/api/hr/working-hours/copy", {"from_staff_id": 1, "to_staff_ids": [2], "mode": "replace", "extra_field": 1}),
        ("POST", "/api/leave", {"staff_id": 1, "leave_type_value": "Casual", "from_date": "2026-06-08", "to_date": "2026-06-08", "reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/leave/1/cancel", {"reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/followups/1/reminders", {"note": "Called patient", "extra_field": 1}),
        ("POST", "/api/followups/1/unreachable", {"reason": "Valid ten plus reason", "extra_field": 1}),
        ("POST", "/api/followups/1/move-due-date", {"due_on": "2026-06-15", "reason": "Valid ten plus reason", "extra_field": 1}),
    ]
    for method, path, body in calls:
        res = client.request(method, path, json=body, headers=CSRF_HEADERS)
        assert res.status_code == 422, f"{method} {path} -> {res.status_code}: {res.text}"
        err = res.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert len(err["fields"]) >= 1

    with Session(engine) as s:
        assert int(s.scalar(select(func.count(AuditLog.id))) or 0) == audit_before


def test_t1_calendar_body_over_1mb_refused_413(api_env) -> None:
    """Calendar endpoints refuse request bodies larger than 1 MB (1,048,576 bytes) with 413 PAYLOAD_TOO_LARGE."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    oversized = '{"reason":"' + ("A" * (MAX_REQUEST_BODY_BYTES + 128)) + '"}'
    for path in ("/api/appointments", "/api/appointments/1/cancel"):
        res = client.post(
            path,
            content=oversized,
            headers={**CSRF_HEADERS, "Content-Type": "application/json"},
        )
        assert res.status_code == 413, f"{path}: {res.status_code}"
        assert res.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
