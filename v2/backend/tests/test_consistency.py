"""Cross-module consistency tests and Billing/downstream placeholders (P-0)."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import permissions as perm_mod
from app.models.foundation import Staff, UserAccount
from app.services.patient_summary import get_patient_summary
from tests.factories import (
    CSRF_HEADERS,
    api_login,
    book_appointment_api,
    create_patient_api,
    create_staff_with_role,
    freeze_utc,
    set_staff_working_hours,
)

IST = ZoneInfo("Asia/Kolkata")


def build_shared_clinical_story(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    *,
    with_checkin: bool = True,
) -> dict:
    """Build the canonical cross-module story step by step: doctor, shifts, patient, booked appointment, check-in."""
    mon = date(2026, 6, 8)
    freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doctor, doc_pw = create_staff_with_role(
        client,
        full_name="Dr. Story Clinician",
        username="dr_story_p0",
        role_names=["Doctor"],
    )
    set_staff_working_hours(
        client,
        doctor["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    patient = create_patient_api(
        client,
        full_name="Meera Krishnan",
        phone="9876543210",
        aadhaar="2345 6789 0123",
        date_of_birth="1992-07-15",
        sex="female",
    )
    # Record a severe allergy so allergy alert flag is exercised across modules
    al_res = client.post(
        f"/api/patients/{patient['id']}/allergies",
        json={"substance": "Latex", "severity": "severe", "reaction": "Rash"},
        headers=CSRF_HEADERS,
    )
    assert al_res.status_code == 201, al_res.text

    appointment = book_appointment_api(
        client,
        patient_id=patient["id"],
        staff_id=doctor["id"],
        target_date=mon,
        start_time="10:00",
        kind="assessment",
    )

    episode = None
    if with_checkin:
        ci_res = client.post(
            f"/api/appointments/{appointment['id']}/check-in",
            json={},
            headers=CSRF_HEADERS,
        )
        assert ci_res.status_code == 200, ci_res.text
        appointment = ci_res.json()["appointment"]
        episode = ci_res.json()["episode"]

    return {
        "date": mon,
        "doctor": doctor,
        "doctor_password": doc_pw,
        "patient": patient,
        "appointment": appointment,
        "episode": episode,
    }


def test_consistency_appointment_identical_across_today_week_day_and_detail(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same appointment reports identical status, times, and clinician across today, week, day, and detail."""
    client, _engine, _url = api_env
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=False)
    mon: date = story["date"]
    appt_id = story["appointment"]["id"]

    def _assert_same_appt(expected_status: str) -> None:
        today_list = client.get("/api/calendar/today").json()[expected_status]
        week_list = client.get(f"/api/calendar/week?start={mon.isoformat()}").json()["appointments"]
        day_list = client.get(f"/api/calendar/day?date={mon.isoformat()}").json()["appointments"]
        detail = client.get(f"/api/appointments/{appt_id}").json()

        a_today = next(a for a in today_list if a["id"] == appt_id)
        a_week = next(a for a in week_list if a["id"] == appt_id)
        a_day = next(a for a in day_list if a["id"] == appt_id)

        fields = (
            "id",
            "code",
            "status",
            "kind",
            "staff_id",
            "staff_name",
            "local_date",
            "local_start_time",
            "local_end_time",
            "starts_at",
            "ends_at",
        )
        for key in fields:
            assert a_today[key] == detail[key]
            assert a_week[key] == detail[key]
            assert a_day[key] == detail[key]
        assert detail["status"] == expected_status

    _assert_same_appt("booked")

    ci = client.post(f"/api/appointments/{appt_id}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci.status_code == 200
    _assert_same_appt("arrived")


def test_consistency_patient_identical_across_directory_record_calendar_and_summary(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same patient reports identical name, code, age, sex, masked phone, and allergy flag everywhere."""
    client, engine, _url = api_env
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=True)
    mon: date = story["date"]
    patient_id = story["patient"]["id"]
    appt_id = story["appointment"]["id"]

    directory_item = client.get("/api/patients?q=Meera").json()["items"][0]
    record = client.get(f"/api/patients/{patient_id}").json()
    day_appt = client.get(f"/api/calendar/day?date={mon.isoformat()}").json()["appointments"][0]
    week_appt = client.get(f"/api/calendar/week?start={mon.isoformat()}").json()["appointments"][0]
    appt_detail = client.get(f"/api/appointments/{appt_id}").json()

    with Session(engine) as session:
        from sqlalchemy import select

        staff = session.scalar(select(Staff).where(Staff.id == story["doctor"]["id"]))
        acct = session.scalar(select(UserAccount).where(UserAccount.staff_id == story["doctor"]["id"]))
        assert staff is not None and acct is not None
        ctx = perm_mod.build_user_context(session, session_id=0, account=acct, staff=staff)
        summary = get_patient_summary(session, ctx, patient_id)

    for source_name, code, name, age, sex in (
        ("directory", directory_item["code"], directory_item["full_name"], directory_item["age"], directory_item["sex"]),
        ("record", record["code"], record["full_name"], record["age"], record["sex"]),
        ("summary", summary.code, summary.display_name, summary.age, summary.sex),
        ("calendar_day", day_appt["patient_code"], day_appt["patient_name"], day_appt["patient_age"], day_appt["patient_sex"]),
        ("calendar_week", week_appt["patient_code"], week_appt["patient_name"], week_appt["patient_age"], week_appt["patient_sex"]),
        ("appointment_detail", appt_detail["patient_code"], appt_detail["patient_name"], appt_detail["patient_age"], appt_detail["patient_sex"]),
    ):
        assert code == record["code"], source_name
        assert name == record["full_name"], source_name
        assert age == record["age"], source_name
        assert sex == record["sex"], source_name

    assert directory_item["masked_phone"] == summary.masked_phone
    assert day_appt["patient_masked_phone"] == summary.masked_phone
    assert directory_item["has_severe_allergy"] is True
    assert record["has_severe_allergy"] is True
    assert summary.has_severe_allergy is True


def _price_services(client: TestClient) -> None:
    for name, kind, price in (("Consultation", "consultation", "1000"), ("Registration fee", "registration", "200")):
        res = client.post(
            "/api/billing/services",
            json={"name": name, "kind": kind, "pricing": "per_visit", "price_rupees": price, "category_value": "Consultation"},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 201, res.text


def test_consistency_billed_session_dues_identical_on_every_screen(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Book, arrive, bill, issue, credit: dues agree on the invoice list, detail, patient account and the interface."""
    client, engine, _url = api_env
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=True)
    patient_id = story["patient"]["id"]
    appt_id = story["appointment"]["id"]
    _price_services(client)

    from app.services import billing_interface

    def dues_everywhere(expected: int, invoice_id: int | None) -> None:
        with Session(engine) as session:
            assert billing_interface.get_patient_dues(session, patient_id) == expected
            assert billing_interface.get_patient_account(session, patient_id).dues_paise == expected
        assert client.get(f"/api/billing/patients/{patient_id}/account").json()["dues_paise"] == expected
        if invoice_id is not None:
            detail = client.get(f"/api/invoices/{invoice_id}").json()
            row = next(i for i in client.get(f"/api/invoices?patient_id={patient_id}").json()["items"] if i["id"] == invoice_id)
            assert detail["totals"]["balance_paise"] == row["balance_paise"]
            if detail["status"] == "issued":
                assert detail["totals"]["balance_paise"] == expected

    dues_everywhere(0, None)
    items = client.get(f"/api/billing/patients/{patient_id}/billable-items").json()["items"]
    assert [i["source_id"] for i in items if i["source_type"] == "consultation"] == [appt_id]

    inv = client.post(
        "/api/invoices", json={"patient_id": patient_id, "items": [{"source_type": "consultation", "source_id": appt_id}]}, headers=CSRF_HEADERS
    ).json()
    dues_everywhere(0, inv["id"])  # a draft is not owed yet
    assert client.get(f"/api/billing/patients/{patient_id}/billable-items").json()["items"][0]["source_type"] != "consultation"

    issued = client.post(f"/api/invoices/{inv['id']}/issue", json={}, headers=CSRF_HEADERS).json()
    assert issued["totals"]["total_paise"] == 100000
    dues_everywhere(100000, inv["id"])

    cn = client.post(
        f"/api/invoices/{inv['id']}/credit-notes",
        json={"amount_rupees": "250", "kind": "adjustment", "reason": "Part of the visit was not done"},
        headers=CSRF_HEADERS,
    )
    assert cn.status_code == 201, cn.text
    dues_everywhere(75000, inv["id"])
    assert client.get("/api/billing/summary").json()["outstanding_paise"] == 75000
    assert client.get(f"/api/invoices/{inv['id']}/print").json() == client.get(f"/api/invoices/{inv['id']}").json()


def test_consistency_registration_fee_status_follows_the_invoice(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Registration fee goes not_charged, due (draft and issued), then paid once the balance is cleared."""
    client, engine, _url = api_env
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=False)
    patient_id = story["patient"]["id"]
    _price_services(client)

    def status_everywhere() -> str:
        from app.services import billing_interface

        with Session(engine) as session:
            from_interface = billing_interface.get_registration_fee_status(session, patient_id)
        from_api = client.get(f"/api/billing/patients/{patient_id}/account").json()["registration_fee_status"]
        assert from_interface == from_api
        return from_api

    assert status_everywhere() == "not_charged"
    inv = client.post(
        "/api/invoices", json={"patient_id": patient_id, "items": [{"source_type": "registration", "source_id": patient_id}]}, headers=CSRF_HEADERS
    ).json()
    assert status_everywhere() == "due"
    client.post(f"/api/invoices/{inv['id']}/issue", json={}, headers=CSRF_HEADERS)
    assert status_everywhere() == "due"
    client.post(
        f"/api/invoices/{inv['id']}/credit-notes",
        json={"amount_rupees": "200", "kind": "adjustment", "reason": "Registration fee waived by management"},
        headers=CSRF_HEADERS,
    )
    assert status_everywhere() == "paid"


def _collections_story(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=True)
    _price_services(client)
    patient_id = story["patient"]["id"]
    inv = client.post(
        "/api/invoices", json={"patient_id": patient_id, "items": [{"source_type": "consultation", "source_id": story["appointment"]["id"]}]}, headers=CSRF_HEADERS
    ).json()
    issued = client.post(f"/api/invoices/{inv['id']}/issue", json={}, headers=CSRF_HEADERS).json()
    return story, patient_id, issued


def _same_everywhere(client: TestClient, engine, patient_id: int, invoice_id: int, expected_balance: int, expected_advance: int) -> None:
    """The invoice screen, patient account, billing_interface and statement all show the same numbers."""
    from app.services import billing_interface

    detail = client.get(f"/api/invoices/{invoice_id}").json()
    account = client.get(f"/api/billing/patients/{patient_id}/account-detail").json()
    row = next(i for i in account["invoices"] if i["id"] == invoice_id)
    listed = next(i for i in client.get(f"/api/invoices?patient_id={patient_id}").json()["items"] if i["id"] == invoice_id)
    statement = client.get(f"/api/billing/patients/{patient_id}/statement?date_from=2026-01-01&date_to=2026-12-31").json()
    with Session(engine) as session:
        dues = billing_interface.get_patient_dues(session, patient_id)
        acct = billing_interface.get_patient_account(session, patient_id)
    assert detail["totals"]["balance_paise"] == row["balance_paise"] == listed["balance_paise"] == expected_balance
    assert dues == acct.dues_paise == account["dues_paise"] == expected_balance
    assert acct.advance_held_paise == account["advance_held_paise"] == expected_advance
    assert statement["closing_paise"] == expected_balance - expected_advance == statement["current"]["net_paise"]


def _pay(client: TestClient, patient_id: int, amount: str, invoice_id: int | None = None, kind: str = "payment") -> dict:
    body = {"patient_id": patient_id, "kind": kind, "amount_rupees": amount, "method_value": "Cash", "allocations": []}
    if invoice_id is not None:
        body["allocations"] = [{"invoice_id": invoice_id, "amount_rupees": amount}]
    res = client.post("/api/payments", json=body, headers=CSRF_HEADERS)
    assert res.status_code == 201, res.text
    return res.json()


def test_consistency_payment_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    _story, pid, inv = _collections_story(client, monkeypatch)
    _same_everywhere(client, engine, pid, inv["id"], 100000, 0)
    _pay(client, pid, "400", inv["id"])
    _same_everywhere(client, engine, pid, inv["id"], 60000, 0)
    _pay(client, pid, "600", inv["id"])
    _same_everywhere(client, engine, pid, inv["id"], 0, 0)


def test_consistency_advance_applied_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    _story, pid, inv = _collections_story(client, monkeypatch)
    adv = _pay(client, pid, "700", kind="advance_deposit")
    _same_everywhere(client, engine, pid, inv["id"], 100000, 70000)
    res = client.post(f"/api/invoices/{inv['id']}/apply-advance", json={"payment_id": adv["id"], "amount_rupees": "300"}, headers=CSRF_HEADERS)
    assert res.status_code == 200, res.text
    _same_everywhere(client, engine, pid, inv["id"], 70000, 40000)


def test_consistency_refund_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    _story, pid, inv = _collections_story(client, monkeypatch)
    adv = _pay(client, pid, "500", kind="advance_deposit")
    req = client.post("/api/refunds", json={"payment_id": adv["id"], "amount_rupees": "200", "reason": "Patient asked for money back", "method_value": "Cash"}, headers=CSRF_HEADERS).json()
    _same_everywhere(client, engine, pid, inv["id"], 100000, 50000)  # nothing moves until it is paid out
    assert client.post(f"/api/refunds/{req['id']}/decision", json={"decision": "approve"}, headers=CSRF_HEADERS).status_code == 200
    assert client.post(f"/api/refunds/{req['id']}/process", json={"method_value": "Cash"}, headers=CSRF_HEADERS).status_code == 200
    _same_everywhere(client, engine, pid, inv["id"], 100000, 30000)


def test_consistency_waiver_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    _story, pid, inv = _collections_story(client, monkeypatch)
    res = client.post(f"/api/invoices/{inv['id']}/waivers", json={"amount_rupees": "250", "reason_value": "Management concession"}, headers=CSRF_HEADERS)
    assert res.status_code == 201, res.text
    _same_everywhere(client, engine, pid, inv["id"], 75000, 0)
    assert client.get(f"/api/invoices/{inv['id']}").json()["totals"]["waived_paise"] == 25000


def test_consistency_reversal_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    _story, pid, inv = _collections_story(client, monkeypatch)
    p = _pay(client, pid, "1000", inv["id"])
    _same_everywhere(client, engine, pid, inv["id"], 0, 0)
    res = client.post(f"/api/payments/{p['id']}/reverse", json={"reason": "Cheque bounced at the bank"}, headers=CSRF_HEADERS)
    assert res.status_code == 200, res.text
    _same_everywhere(client, engine, pid, inv["id"], 100000, 0)
    assert client.get(f"/api/payments/{p['id']}/receipt").json()["cancelled"] is True


def test_consistency_registration_fee_collected_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    story = build_shared_clinical_story(client, monkeypatch, with_checkin=False)
    _price_services(client)
    pid = story["patient"]["id"]
    res = client.post(
        f"/api/billing/patients/{pid}/registration-fee", json={"action": "collect", "payment": {"method_value": "Cash"}}, headers=CSRF_HEADERS
    )
    assert res.status_code == 200, res.text
    inv_id = res.json()["invoice_id"]
    from app.services import billing_interface

    with Session(engine) as session:
        assert billing_interface.get_registration_fee_status(session, pid) == "paid"
        assert billing_interface.get_patient_dues(session, pid) == 0
    assert client.get(f"/api/billing/patients/{pid}/account").json()["registration_fee_status"] == "paid"
    _same_everywhere(client, engine, pid, inv_id, 0, 0)
    receipt = client.get(f"/api/payments/{res.json()['payment_id']}/receipt").json()
    assert receipt["amount_paise"] == 20000 and receipt["allocations"][0]["invoice_id"] == inv_id


def _b3_everywhere(story, expected_dues: int, invoice_id: int | None = None) -> dict:
    """Patient dues agree on the invoice, patient account, receivables, interface and statement (corporate excluded)."""
    from app.services import billing_interface

    client, pid = story.client, story.patient["id"]
    account = client.get(f"/api/billing/patients/{pid}/account-detail").json()
    recv = client.get("/api/receivables?billed_to=patient").json()
    statement = client.get(f"/api/billing/patients/{pid}/statement?date_from=2026-01-01&date_to=2026-12-31").json()
    with Session(story.engine) as session:
        dues = billing_interface.get_patient_dues(session, pid)
        acct = billing_interface.get_patient_account(session, pid)
    assert dues == acct.dues_paise == account["dues_paise"] == recv["total_outstanding_paise"] == expected_dues
    assert statement["closing_paise"] == expected_dues - acct.advance_held_paise
    if invoice_id is not None:
        assert client.get(f"/api/invoices/{invoice_id}").json()["totals"]["balance_paise"] == next(i for i in account["invoices"] if i["id"] == invoice_id)["balance_paise"]
    return account


def _b3_story(api_env, monkeypatch):
    from tests.test_billing_b1 import Story

    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


def test_consistency_package_sold_and_paid(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_billing_b2 import pay
    from tests.test_billing_b3_packages import purchase, sold

    story = _b3_story(api_env, monkeypatch)
    p = sold(story)
    inv_id = p["invoice"]["id"]
    _b3_everywhere(story, 500000, inv_id)
    pay(story, "1500", inv_id)
    _b3_everywhere(story, 350000, inv_id)
    m = purchase(story, p["id"])["measures"]
    assert m["receivable_paise"] == 350000 and m["collected_paise"] == 150000 and m["billed_paise"] == 500000


def test_consistency_package_session_consumed(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_billing_b3_packages import add_visit, billable_ids, complete, purchase, sold

    story = _b3_story(api_env, monkeypatch)
    p = sold(story)
    appt = add_visit(story, status="arrived")
    assert complete(story, appt).status_code == 200
    _b3_everywhere(story, 500000, p["invoice"]["id"])  # a covered session adds nothing to bill
    d = purchase(story, p["id"])
    assert (d["sessions_used"], d["sessions_remaining"]) == (1, 4) and appt not in billable_ids(story)
    assert d["measures"]["recognised_paise"] == 100000 and d["measures"]["consumed_value_paise"] == 100000


def test_consistency_package_expiry(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date

    from sqlalchemy import text as sql

    from tests.test_billing_b3_packages import _advance_clock, purchase, sold
    from app.services import package_service

    story = _b3_story(api_env, monkeypatch)
    p = sold(story, valid_days=5)
    _advance_clock(monkeypatch, 9)
    assert purchase(story, p["id"])["effective_status"] == "expired"
    with Session(story.engine) as s:
        branch_id = s.scalar(sql("SELECT id FROM branch LIMIT 1"))
        assert package_service.close_expired_packages(s, branch_id, date(2026, 6, 17)) == 1
        s.commit()
    assert purchase(story, p["id"])["status"] == "expired"
    _b3_everywhere(story, 500000, p["invoice"]["id"])  # expiry never changes what is owed


def test_consistency_package_unused_refund(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_billing_b2 import pay
    from tests.test_billing_b3_packages import _used, purchase, sold

    story = _b3_story(api_env, monkeypatch)
    p = sold(story)
    pay(story, "5000", p["invoice"]["id"])
    _used(story, 2)
    res = story.client.post(f"/api/packages/purchases/{p['id']}/refund-unused", json={"reason": "Patient is relocating abroad"}, headers=CSRF_HEADERS).json()
    rid = res["refund_request"]["id"]
    story.client.post(f"/api/refunds/{rid}/decision", json={"decision": "approve"}, headers=CSRF_HEADERS)
    story.client.post(f"/api/refunds/{rid}/process", json={"method_value": "Cash"}, headers=CSRF_HEADERS)
    _b3_everywhere(story, 0, p["invoice"]["id"])
    m = purchase(story, p["id"])["measures"]
    assert m["adjustment_paise"] == 300000 and m["refunded_paise"] == 300000 and m["receivable_paise"] == 0 and m["overpaid_paise"] == 0


def test_consistency_corporate_invoice_consolidated_and_payment(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_billing_b3_corporate import _consolidate, corp_invoice, cpay, linked_corp, second_corp_invoice

    story = _b3_story(api_env, monkeypatch)
    acct = linked_corp(story)
    a = corp_invoice(story)
    b = second_corp_invoice(story)
    ci = _consolidate(story, acct["id"]).json()
    story.client.post(f"/api/corporate/consolidated/{ci['id']}/issue", json={}, headers=CSRF_HEADERS)
    assert story.client.post(f"/api/corporate/consolidated/{ci['id']}/payments", json={"amount_rupees": "1200", "method_value": "Cash"}, headers=CSRF_HEADERS).status_code == 201
    client = story.client
    account = client.get(f"/api/corporate/accounts/{acct['id']}").json()
    consolidated = client.get(f"/api/corporate/consolidated/{ci['id']}").json()
    recv = client.get(f"/api/receivables?corporate_account_id={acct['id']}").json()
    statement = client.get(f"/api/corporate/accounts/{acct['id']}/statement?date_from=2026-01-01&date_to=2026-12-31").json()
    balances = sum(client.get(f"/api/invoices/{i['id']}").json()["totals"]["balance_paise"] for i in (a, b))
    from app.services import billing_interface

    with Session(story.engine) as session:
        assert billing_interface.get_patient_dues(session, story.patient["id"]) == 0  # billed to the corporate account, not the patient
    assert account["account"]["outstanding_paise"] == consolidated["totals"]["balance_paise"] == recv["total_outstanding_paise"] == balances == 60000
    assert statement["closing_paise"] == statement["current"]["outstanding_paise"] == 60000
    _b3_everywhere(story, 0)


def test_consistency_receivable_ageing(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import timedelta

    from tests.test_billing_b3_corporate import go_to, issued_with_due, receivables
    from tests.test_billing_b1 import MON

    story = _b3_story(api_env, monkeypatch)
    inv = issued_with_due(story, MON.isoformat())
    go_to(monkeypatch, MON + timedelta(days=75))
    data = receivables(story)
    assert [r["bucket"] for r in data["rows"]] == ["61-90"] and data["rows"][0]["days_past_due"] == 75
    assert next(b for b in data["buckets"] if b["bucket"] == "61-90")["balance_paise"] == data["total_outstanding_paise"] == 100000
    _b3_everywhere(story, 100000, inv["id"])


def test_consistency_discharge_clearance_placeholder() -> None:
    pytest.skip("needs Billing")


def test_consistency_day_close_and_expenses_same_number_everywhere(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """B-4: one payment and one expense payment agree across the day close, dashboard, payments list, export and the views."""
    import csv
    import io

    from sqlalchemy import text

    from tests.test_billing_b2 import pay
    from tests.test_billing_b4 import cash_counted, close_body, kpi, make_expense, pay_exp, preview

    story = _b3_story(api_env, monkeypatch)
    client = story.client
    inv = story.issued()
    assert pay(story, "700", inv["id"], method="Cash").status_code == 201
    assert pay(story, "300", inv["id"], method="UPI", reference="UTR77").status_code == 201
    exp = make_expense(story, "1200")
    assert pay_exp(client, exp["id"], "200", "Cash").status_code == 201
    pre = preview(story)
    dash = client.get("/api/billing/dashboard?range=today").json()
    payments = client.get("/api/payments").json()["items"]
    exports = list(csv.reader(io.StringIO(client.get("/api/exports/payments?format=csv").content.decode("utf-8-sig"))))[6:]
    with Session(story.engine) as s:
        view_collected = s.execute(text("SELECT COALESCE(SUM(amount_paise),0) FROM payment WHERE status='valid'")).scalar()
        view_payable = s.execute(text("SELECT COALESCE(SUM(outstanding_paise),0) FROM v_expense_balance")).scalar()
    assert pre["total_collected_paise"] == kpi(dash, "collections") == sum(p["amount_paise"] for p in payments) == view_collected == 100000
    assert sum(round(float(r[8]) * 100) for r in exports) == 100000
    assert pre["expected_cash_paise"] == 50000 and kpi(dash, "net_cash") == 100000 - 20000
    assert kpi(dash, "payables") == view_payable == client.get("/api/payables").json()["total_outstanding_paise"] == 100000
    closed = client.post("/api/day-close", json=close_body(story, cash_counted(pre)), headers={"X-Requested-With": "hospai", "Origin": "http://testserver"}).json()
    assert closed["expected_cash_paise"] == closed["counted_cash_paise"] == 50000
    assert client.get("/api/day-close").json()["items"][0]["total_expected_paise"] == 80000




def test_consistency_reports_revenue_placeholder() -> None:
    pytest.skip("needs Billing")


def test_consistency_db2b_patient_fields_and_equipment_same_everywhere(api_env) -> None:
    """DB-2B: patient fields read the same on detail, search, database and audit; equipment due list equals the database."""
    import json
    from datetime import timedelta

    from sqlalchemy import text

    from app.core import config as config_mod
    from tests.conftest import CSRF_HEADERS, api_login

    client, engine, _ = api_env
    assert api_login(client).status_code == 200
    created = client.post("/api/patients", json={
        "full_name": "Kavya Reddy", "date_of_birth": "1985-07-09", "sex": "female", "phone": "9812345670", "address_line": "2 Park Lane",
        "city": "Hyderabad", "pincode": "500001", "id_type_value": "Aadhaar", "id_number": "3456 7890 1234",
        "email": "kavya@example.com", "blood_group": "A+", "priority": "high", "known_conditions": "Hypertension",
    }, headers=CSRF_HEADERS).json()
    pid = created["id"]
    upd = client.put(f"/api/patients/{pid}", json={"priority": "urgent", "reason": "Escalated after the doctor review"}, headers=CSRF_HEADERS)
    assert upd.status_code == 200, upd.text
    detail = client.get(f"/api/patients/{pid}").json()
    with engine.connect() as c:
        row = c.execute(text("SELECT blood_group, priority, email, known_conditions FROM patient WHERE id=:i"), {"i": pid}).one()
        after = json.loads(c.execute(text("SELECT after_json FROM audit_log WHERE action='patient.update' AND entity_id=:i ORDER BY id DESC LIMIT 1"), {"i": pid}).scalar_one())
    assert (detail["blood_group"], detail["priority"], detail["email"], detail["known_conditions"]) == tuple(row) == ("A+", "urgent", "kavya@example.com", "Hypertension")
    assert (after["blood_group"], after["priority"]) == ("A+", "urgent")
    today = config_mod.utc_now().date()
    for name, offset in (("Ultrasound", -3), ("TENS", 5), ("Treadmill", 90)):
        res = client.post("/api/catalogues/inventory-items", json={"name": name, "kind": "equipment", "unit": "nos", "next_service_due": (today + timedelta(days=offset)).isoformat()}, headers=CSRF_HEADERS)
        assert res.status_code == 201, res.text
    for window, expected in ((14, 2), (120, 3), (1, 1)):
        api = client.get("/api/catalogues/equipment/due-soon", params={"days": window}).json()["items"]
        with engine.connect() as c:
            sql = c.execute(text("SELECT COUNT(*) FROM inventory_item WHERE kind='equipment' AND next_service_due <= :lim"), {"lim": (today + timedelta(days=window)).isoformat()}).scalar_one()
        assert len(api) == sql == expected
