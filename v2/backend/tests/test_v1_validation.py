"""Phase V-1 comprehensive validation, sanitization, and static hygiene suite."""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.validation import (
    MAX_REQUEST_BODY_BYTES,
    VALIDATOR_REGISTRY,
    FieldValidationError,
    build_validation_catalogue,
    escape_like,
    validate_aadhaar,
    validate_clinical_decimal,
    validate_dob,
    validate_due_date,
    validate_email,
    validate_holiday_date,
    validate_joined_on,
    validate_money_paise,
    validate_money_rupees,
    validate_other_id,
    validate_password_text,
    validate_percent,
    validate_person_name,
    validate_phone_org,
    validate_phone_person,
    validate_pincode,
    validate_reason,
    validate_registration_no,
    validate_search_query,
    validate_short_code,
    validate_sort_field,
    validate_username,
    validate_whole_int,
)
from app.models.foundation import AuditLog
from app.models.patients import Patient
from tests.conftest import CSRF_HEADERS, V2_DIR, api_login


def _valid_patient(**overrides) -> dict:
    data = {
        "full_name": "Kavita Nair",
        "date_of_birth": "1992-07-15",
        "sex": "female",
        "phone": "9876543210",
        "address_line": "24 Cunningham Road",
        "city": "Bengaluru",
        "state": "Karnataka",
        "pincode": "560052",
        "id_type_value": "Aadhaar",
        "id_number": "2345 6789 0123",
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Arjun Mehta", "Arjun Mehta"),
        ("Dr. Priya Sharma", "Dr. Priya Sharma"),
        ("Vikram S.", "Vikram S."),
        ("O'Connor", "O'Connor"),
        ("Mary-Jane Watson", "Mary-Jane Watson"),
        ("  Rohan   Kumar  ", "Rohan Kumar"),
        ("राहुल शर्मा", "राहुल शर्मा"),
        ("శ్రీనివాస్ రావు", "శ్రీనివాస్ రావు"),
    ],
)
def test_v1_person_name_valid(raw: str, expected: str) -> None:
    assert validate_person_name(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "A",
        "Arjun123",
        "Patient 01",
        "-Arjun",
        ".Arjun",
        "Arjun-",
        "Arjun'",
        "Arjun@Hospital",
        "Arjun😊",
        "Arjun\tMehta",
        "Arjun\nMehta",
        "123456",
        "A" * 101,
    ],
)
def test_v1_person_name_rejected(raw: str) -> None:
    with pytest.raises(ValueError):
        validate_person_name(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "9876543210"),
        ("+91 9876543210", "9876543210"),
        ("91 9876543210", "9876543210"),
        ("09876543210", "9876543210"),
        ("98765 43210", "9876543210"),
        ("  +919876543210  ", "9876543210"),
    ],
)
def test_v1_phone_person_valid(raw: str, expected: str) -> None:
    assert validate_phone_person(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "-9238438412",
        "9238438412,9123456780",
        "9238438412/9123456780",
        "923843841",
        "92384384123",
        "5238438412",
        "+1 9238438412",
        "98a7654321",
        "0000000000",
        "9999999999",
        "98765-43210",
        "9876543210😀",
        "\u0669\u0668\u0667\u0666\u0665\u0664\u0663\u0662\u0661\u0660",
        "\uff19\uff18\uff17\uff16\uff15\uff14\uff13\uff12\uff11\uff10",
        "98765\t43210",
        "98765\n43210",
        "          ",
        "9876543210" * 5,
    ],
)
def test_v1_phone_person_rejected(raw: str) -> None:
    with pytest.raises(ValueError):
        validate_phone_person(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "9876543210"),
        ("08023456789", "08023456789"),
        ("080 2345 6789", "08023456789"),
    ],
)
def test_v1_phone_org_valid(raw: str, expected: str) -> None:
    assert validate_phone_org(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "9999999999",
        "00000000",
        "-08023456789",
        "080-23456789",
        "1234567",
        "0801234567890",
        "abc12345",
    ],
)
def test_v1_phone_org_rejected(raw: str) -> None:
    with pytest.raises(ValueError):
        validate_phone_org(raw)


def test_v1_email_pincode_aadhaar_other_id_rules() -> None:
    assert validate_email("  Doctor@Rehab.IN ") == "doctor@rehab.in"
    assert validate_email("", required=False) is None
    for bad_email in ("not-an-email", "a b@c.com", "a@b", "a@@b.com", "x" * 250 + "@a.com"):
        with pytest.raises(ValueError):
            validate_email(bad_email, required=True)

    assert validate_pincode("560001", required=True) == "560001"
    for bad_pin in ("060001", "56001", "5600012", "56000a", "560 001"):
        with pytest.raises(ValueError):
            validate_pincode(bad_pin, required=True)

    assert validate_aadhaar("2345 6789 0123") == ("2345 6789 0123", "234567890123")
    for bad_aadhaar in (
        "123456789012",
        "023456789012",
        "222222222222",
        "2345-6789-0123",
        "23456789012",
        "2345678901234",
        "23456789012a",
        "\uff12\uff13\uff14\uff15\uff16\uff17\uff18\uff19\uff10\uff11\uff12\uff13",
    ):
        with pytest.raises(ValueError):
            validate_aadhaar(bad_aadhaar)

    assert validate_other_id(" ab12345 ") == ("ab12345", "AB12345")
    for bad_id in ("ab12", "ab 12345", "ab-12345", "a" * 21):
        with pytest.raises(ValueError):
            validate_other_id(bad_id)


def test_v1_dates_money_counts_percent_clinical_decimal() -> None:
    today = date(2026, 6, 1)
    assert validate_dob("2024-02-29", on_date=today) == date(2024, 2, 29)
    for bad_dob in ("2023-02-29", "2027-01-01", "1899-12-31", "1905-01-01"):
        with pytest.raises(ValueError):
            validate_dob(bad_dob, on_date=today)

    assert validate_holiday_date("2026-08-15", on_date=today) == date(2026, 8, 15)
    with pytest.raises(ValueError):
        validate_holiday_date(str(today + timedelta(days=365 * 6)), on_date=today)

    assert validate_joined_on("2020-01-10", on_date=today) == date(2020, 1, 10)
    with pytest.raises(ValueError):
        validate_joined_on("1949-12-31", on_date=today)

    assert validate_due_date("2030-01-01") == date(2030, 1, 1)
    with pytest.raises(ValueError):
        validate_due_date("1999-12-31")

    assert validate_money_rupees("0.00") == 0
    assert validate_money_rupees("499.50") == 49950
    for bad_money in ("-1.00", "10.123", "abc", "10000000.00", float("nan"), float("inf")):
        with pytest.raises(ValueError):
            validate_money_rupees(bad_money, allow_zero=True)
    with pytest.raises(ValueError):
        validate_money_rupees("0.00", allow_zero=False)
    assert validate_money_paise(100, allow_zero=False) == 100
    with pytest.raises(ValueError):
        validate_money_paise(0, allow_zero=False)
    with pytest.raises(ValueError):
        validate_money_paise(True)

    assert validate_whole_int("10", minimum=1, maximum=200) == 10
    for bad_int in (True, "10.5", "-1", "201", "nan"):
        with pytest.raises(ValueError):
            validate_whole_int(bad_int, minimum=0, maximum=200)

    assert str(validate_percent("12.5")) == "12.5"
    for bad_pct in ("-1", "100.01", "12.345", "NaN"):
        with pytest.raises(ValueError):
            validate_percent(bad_pct)

    assert str(validate_clinical_decimal("-12.34")) == "-12.34"
    for bad_dec in ("Infinity", "NaN", "100001", "1.234"):
        with pytest.raises(ValueError):
            validate_clinical_decimal(bad_dec)


def test_v1_codes_reasons_search_password_and_escape_like() -> None:
    assert validate_username("Dr.Asha_01") == "dr.asha_01"
    for bad_user in ("1asha", "ab", "asha@1", "a" * 31):
        with pytest.raises(ValueError):
            validate_username(bad_user)

    assert validate_registration_no("KMC/1234-A", required=True) == "KMC/1234-A"
    with pytest.raises(ValueError):
        validate_registration_no("KMC 1234", required=True)

    assert validate_short_code("VAS-01") == "VAS-01"
    with pytest.raises(ValueError):
        validate_short_code("bad code!")

    assert validate_reason("Verified Aadhaar card document", min_length=10, required=True) == "Verified Aadhaar card document"
    for bad_reason in ("short", "aaaaaaaaaaaa", "a a a a a a", "Reason\x00bad"):
        with pytest.raises(ValueError):
            validate_reason(bad_reason, min_length=10, required=True)

    assert validate_password_text("Secret123!", min_length=8) == "Secret123!"
    with pytest.raises(ValueError):
        validate_password_text("short", min_length=8)
    with pytest.raises(ValueError):
        validate_password_text("Pass\x07word", min_length=8)

    assert escape_like("50%_off\\now") == "50\\%\\_off\\\\now"
    assert validate_search_query("  knee   rehab ") == "knee rehab"
    with pytest.raises(ValueError):
        validate_search_query("a" * 101)
    assert validate_sort_field("name", frozenset({"name", "code"}), "code") == "name"
    with pytest.raises(FieldValidationError):
        validate_sort_field("drop_table", frozenset({"name", "code"}), "code")


def test_v1_validation_catalogue_endpoint_and_registry_parity(api_env) -> None:
    client, _engine, _url = api_env
    unauth = client.get("/api/validation-rules")
    assert unauth.status_code == 401

    assert api_login(client).status_code == 200
    res = client.get("/api/validation-rules")
    assert res.status_code == 200
    body = res.json()
    assert body["max_body_bytes"] == MAX_REQUEST_BODY_BYTES
    assert set(body["rules"].keys()) == set(VALIDATOR_REGISTRY.keys())
    assert len(body["rules"]) == 52  # 46 core + 3 billing rules (B-1) + 3 DB-2B rules
    assert body == build_validation_catalogue()
    assert body["rules"]["phone_person"]["filter_mode"] == "phone"

    # Every one of the 40 registered validator callables succeeds on a canonical input and rejects blank/invalid input
    sample_valid = {
        "person_name": "Kavita Nair",
        "phone_person": "9876543210",
        "phone_org": "08023456789",
        "email": "care@rehab.in",
        "pincode": "560001",
        "aadhaar": "2345 6789 0123",
        "other_id": "PASS1234",
        "dob": "1990-05-14",
        "holiday_date": date.today().isoformat(),
        "joined_on": "2022-01-10",
        "due_date": "2028-01-01",
        "money": "499.50",
        "money_nonzero": "100.00",
        "sessions_count": 10,
        "valid_days": 60,
        "reorder_level": 5,
        "expected_duration_weeks": 6,
        "age_years": 35,
        "vital_age_years": 35,
        "sort_order": 1,
        "tax_basis_points": 1800,
        "percent_int": 50,
        "percent": "12.50",
        "clinical_decimal": "98.6",
        "username": "therapist_one",
        "username_login": "admin",
        "registration_no": "KMC/1234",
        "short_code": "VAS-01",
        "autocorrect_typed": "c/o",
        "autocorrect_replacement": "complains of",
        "short_text": "Knee pain",
        "long_text": "Line 1\nLine 2",
        "reason_short": "Valid short reason",
        "reason_long": "Verified Aadhaar identity card",
        "reason_500": "Patient requested rescheduling today",
        "time_hhmm": "09:30",
        "booking_date": date.today().isoformat(),
        "working_hours_date": date.today().isoformat(),
        "weekday": 0,
        "followup_label": "6-week Physio Review",
        "search_query": "knee",
        "password": "StrongPass!1",
        "password_login": "pass",
        "positive_id": 1,
        "page": 1,
        "page_size": 25,
        "billing_discount_percent": "12.5",
        "billing_qty": 2,
        "default_sets": 3,
        "default_reps": 12,
        "turnaround_hours": 24,
        "billing_session_minutes": 45,
    }
    assert set(sample_valid.keys()) == set(VALIDATOR_REGISTRY.keys())
    for key, val in sample_valid.items():
        validator = VALIDATOR_REGISTRY[key]
        validator(val)
        bad = "" if isinstance(val, str) else -999
        if key == "search_query":
            bad = "x" * 101
        elif key == "clinical_decimal":
            bad = "NaN"
        with pytest.raises(ValueError):
            validator(bad)


def test_v1_api_endpoints_reject_bad_inputs_with_fields_and_zero_audit(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Seed one valid adult patient and one enquiry for nested tests
    pt_res = client.post("/api/patients", json=_valid_patient(), headers=CSRF_HEADERS)
    assert pt_res.status_code == 201, pt_res.text
    patient_id = pt_res.json()["id"]

    # Confirm accepted Indian mobile variants normalize cleanly via API
    for full_name, accepted_phone, aadhaar in [
        ("Sita Devi", "+91 98765 43210", "3456 7890 1234"),
        ("Radha Iyer", "09876543210", "4567 8901 2345"),
        ("Meena Pillai", "98765 43210", "5678 9012 3456"),
    ]:
        ok_pt = client.post(
            "/api/patients",
            json=_valid_patient(
                full_name=full_name,
                phone=accepted_phone,
                id_number=aadhaar,
            ),
            headers=CSRF_HEADERS,
        )
        assert ok_pt.status_code == 201, ok_pt.text
        assert ok_pt.json()["phone"] == "9876543210"

    enq_res = client.post(
        "/api/enquiries",
        json={"name": "Meera Nair", "phone": "9811122233", "need": "Back pain"},
        headers=CSRF_HEADERS,
    )
    assert enq_res.status_code == 201, enq_res.text
    enquiry_id = enq_res.json()["id"]

    with Session(engine) as session:
        audit_before = int(session.scalar(select(func.count(AuditLog.id))) or 0)
        patient_before = int(session.scalar(select(func.count(Patient.id))) or 0)

    bad_requests = [
        ("POST", "/api/patients", _valid_patient(phone="-9238438412", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(phone="9238438412,9123456780", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(phone="923843841", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(phone="92384384123", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(phone="5238438412", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(phone="0000000000", id_number="6789 0123 4567"), "phone"),
        ("POST", "/api/patients", _valid_patient(full_name="Arjun 01", id_number="6789 0123 4567"), "full_name"),
        ("POST", "/api/patients", _valid_patient(id_number="23456789012"), "id_number"),
        ("POST", "/api/patients", _valid_patient(pincode="000000", id_number="6789 0123 4567"), "pincode"),
        ("POST", "/api/patients", _valid_patient(date_of_birth="2099-01-01", id_number="6789 0123 4567"), "date_of_birth"),
        ("POST", "/api/patients", _valid_patient(evil_extra="hack"), "evil_extra"),
        ("POST", "/api/patients", _valid_patient(sex="alien"), "sex"),
        ("PUT", f"/api/patients/{patient_id}", {"phone": "9238438412,9123456780"}, "phone"),
        ("POST", f"/api/patients/{patient_id}/guardians", {"name": "Mom1", "phone": "9876543210", "relationship_value": "Mother"}, "name"),
        ("POST", f"/api/patients/{patient_id}/allergies", {"substance": "Dust", "severity": "fatal"}, "severity"),
        ("POST", f"/api/patients/{patient_id}/break-glass", {"reason": "short"}, "reason"),
        ("POST", "/api/enquiries", {"name": "Lead", "phone": "5238438412"}, "phone"),
        ("POST", f"/api/enquiries/{enquiry_id}/followups", {"note": "   "}, "note"),
        ("POST", f"/api/enquiries/{enquiry_id}/lost", {"reason": "xx"}, "reason"),
        ("POST", "/api/staff", {"full_name": "Good Name", "username": "1baduser"}, "username"),
        ("POST", "/api/staff", {"full_name": "Good Name", "username": "good_user", "phone": "98a7654321"}, "phone"),
        ("POST", "/api/roles", {"name": "   "}, "name"),
        ("PUT", "/api/settings/episode_window_days", {"value": -5}, "value"),
        ("POST", "/api/holidays", {"holiday_date": "2099-01-01", "name": "Far Future"}, "holiday_date"),
        ("POST", "/api/autocorrect", {"typed": "", "replacement": "test"}, "typed"),
        ("POST", "/api/catalogues/services", {"name": "OPD", "kind": "consultation", "pricing": "per_visit", "price_rupees": "-10.00"}, "price_rupees"),
        ("POST", "/api/catalogues/services", {"name": "OPD", "kind": "consultation", "pricing": "per_visit", "price_rupees": "10.999"}, "price_rupees"),
        ("POST", "/api/catalogues/packages", {"name": "Pkg", "sessions_count": 0, "valid_days": 30, "price_rupees": "100.00"}, "sessions_count"),
        ("POST", "/api/catalogues/suppliers", {"name": "Sup", "phone": "9999999999"}, "phone"),
        ("POST", "/api/catalogues/lab-tests", {"name": "CBC", "price_rupees": "100.00", "parameters": [{"name": "Hb", "ref_low": "20", "ref_high": "10"}]}, "parameters"),
        ("POST", "/api/catalogues/outcome-measures", {"code": "VAS", "name": "Pain", "direction": "lower_better", "scale_min": "10", "scale_max": "5"}, "scale_max"),
        ("POST", "/api/catalogues/vital-ranges", {"vital_key": "bp_sys", "low": "140", "high": "90", "age_min_years": 18, "age_max_years": 60}, "high"),
    ]

    for method, path, payload, expected_field in bad_requests:
        resp = client.request(method, path, json=payload, headers=CSRF_HEADERS)
        assert resp.status_code == 422, f"{method} {path} expected 422, got {resp.status_code}: {resp.text}"
        err = resp.json()["error"]
        if path.startswith("/api/settings/"):
            assert err["code"] in ("VALIDATION_ERROR", "INVALID_SETTING_VALUE"), err
            continue
        assert err["code"] == "VALIDATION_ERROR", f"{method} {path} bad error code: {err}"
        assert isinstance(err.get("fields"), dict) and len(err["fields"]) >= 1, f"Missing fields dict for {method} {path}: {err}"
        assert any(expected_field in k for k in err["fields"]), f"Expected field {expected_field!r} in {err['fields']}"

    with Session(engine) as session:
        audit_after = int(session.scalar(select(func.count(AuditLog.id))) or 0)
        patient_after = int(session.scalar(select(func.count(Patient.id))) or 0)
    assert audit_after == audit_before
    assert patient_after == patient_before


def test_v1_request_body_over_1mb_returns_413_and_strict_query_path_bounds(api_env) -> None:
    client: TestClient
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    oversized_body = '{"full_name":"' + ("A" * (MAX_REQUEST_BODY_BYTES + 128)) + '"}'
    big_res = client.post(
        "/api/patients",
        content=oversized_body,
        headers={**CSRF_HEADERS, "Content-Type": "application/json"},
    )
    assert big_res.status_code == 413
    assert big_res.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

    for bad_path in ("/api/patients/0", "/api/patients/-1", "/api/patients/abc", "/api/enquiries/0"):
        res = client.get(bad_path)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    for bad_query in (
        "/api/patients?page=0",
        "/api/patients?page_size=0",
        "/api/patients?page_size=101",
        "/api/patients?q=" + ("a" * 101),
        "/api/audit?page_size=51",
    ):
        res = client.get(bad_query)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_v1_search_escaping_and_stored_xss_literal_roundtrip(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Create two suppliers: one with literal "%" and one without, plus literal "_"
    s1 = client.post("/api/catalogues/suppliers", json={"name": "Fifty% Pharma"}, headers=CSRF_HEADERS)
    s2 = client.post("/api/catalogues/suppliers", json={"name": "Alpha_Care Supply"}, headers=CSRF_HEADERS)
    s3 = client.post("/api/catalogues/suppliers", json={"name": "Plain Medical"}, headers=CSRF_HEADERS)
    assert s1.status_code == 201 and s2.status_code == 201 and s3.status_code == 201

    hit_pct = client.get("/api/catalogues/suppliers?q=%25").json()
    assert [x["name"] for x in hit_pct] == ["Fifty% Pharma"]

    hit_und = client.get("/api/catalogues/suppliers?q=_").json()
    assert [x["name"] for x in hit_und] == ["Alpha_Care Supply"]

    # Stored XSS payload in free text comes back verbatim in JSON and does not match unrelated searches
    xss = "<img src=x onerror=alert(1)>"
    pt = client.post(
        "/api/patients",
        json=_valid_patient(address_line=xss, id_number="3456 7890 1234", phone="9822233344"),
        headers=CSRF_HEADERS,
    )
    assert pt.status_code == 201, pt.text
    assert pt.json()["address_line"] == xss
    assert client.get(f"/api/patients/{pt.json()['id']}").json()["address_line"] == xss

    # Literal "%" search on patients must not act as SQL wildcard matching everyone
    pt_pct = client.get("/api/patients?q=%25").json()
    assert pt_pct["total"] == 0


def test_v1_frontend_static_validation_hygiene_and_no_em_dash() -> None:
    frontend_dir = V2_DIR / "frontend"
    banned_dom = re.compile(r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b")
    regex_literal = re.compile(r"(?:new\s+RegExp\s*\(|(?<=[=(,:\s!])/(?![/*])(?:\\.|[^/\n])+/[gimsuvy]*)")
    js_string_re = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`')
    raw_input_re = re.compile(r'el\s*\(\s*["\'](?:input|textarea)["\']\s*,\s*\{([^}]*)\}', re.DOTALL)

    for html_path in frontend_dir.glob("*.html"):
        text = html_path.read_text(encoding="utf-8")
        assert not banned_dom.search(text), f"Unsafe DOM sink in {html_path}"
        assert "\u2014" not in text, f"Em dash found in {html_path}"

    for js_path in sorted(frontend_dir.rglob("*.js")):
        text = js_path.read_text(encoding="utf-8")
        assert not banned_dom.search(text), f"Unsafe DOM sink in {js_path}"
        assert "\u2014" not in text, f"Em dash found in {js_path}"
        if js_path.name == "validate.js":
            continue
        no_strings = js_string_re.sub('""', text)
        assert not regex_literal.search(no_strings), f"Regex outside validate.js in {js_path}"
        if "screens" in js_path.parts:
            for m in raw_input_re.finditer(text):
                attrs_block = m.group(1)
                assert ('"checkbox"' in attrs_block or '"radio"' in attrs_block or "'checkbox'" in attrs_block or "'radio'" in attrs_block), (
                    f"Screen {js_path.name} creates non-checkbox/radio input directly via el(): {attrs_block}"
                )

    # Every .ilike(...) call in backend app/ must specify escape="\\"
    backend_app = V2_DIR / "backend" / "app"
    for py_path in sorted(backend_app.rglob("*.py")):
        src = py_path.read_text(encoding="utf-8")
        assert "\u2014" not in src, f"Em dash found in {py_path}"
        for m in re.finditer(r"\.ilike\(([^\n]+)", src):
            assert 'escape="\\\\"' in m.group(1) or "escape='\\\\'" in m.group(1), (
                f"Unescaped .ilike() in {py_path}: {m.group(0)}"
            )
