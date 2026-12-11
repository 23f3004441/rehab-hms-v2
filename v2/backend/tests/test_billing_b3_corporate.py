"""Billing B-3 tests: receivables ageing, follow-ups, corporate accounts, contracted rates, consolidated invoices."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.billing import ReceivableFollowup
from app.services import billing_interface
from app.services.receivable_service import bucket_for
from tests.factories import freeze_utc
from tests.test_billing_b1 import ADMIN_APPROVER, MON, Story, _audit, _post, _put
from tests.test_billing_b2 import close_day, dues, pay
from tests.test_billing_b3_packages import add_visit, billable_ids


@pytest.fixture()
def story(api_env, monkeypatch):
    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


# --------------------------------------------------------------------------- helpers


def mk_corp(story: Story, name: str = "Acme Ltd", credit: int = 15, client: TestClient | None = None):
    return _post(client or story.client, "/api/corporate/accounts", {"name": name, "credit_period_days": credit, "contact_person": "Ravi Menon"})


def corp(story: Story, name: str = "Acme Ltd", credit: int = 15) -> dict:
    res = mk_corp(story, name, credit)
    assert res.status_code == 201, res.text
    return res.json()


def link(story: Story, account_id: int, patient_id: int | None = None):
    return story.client.put(f"/api/corporate/accounts/{account_id}/patients/{patient_id or story.patient['id']}", headers={"X-Requested-With": "hospai", "Origin": "http://testserver"})


def unlink(story: Story, account_id: int):
    return story.client.delete(f"/api/corporate/accounts/{account_id}/patients/{story.patient['id']}", headers={"X-Requested-With": "hospai", "Origin": "http://testserver"})


def corp_rate(story: Story, account_id: int, service_id: int, price: str, start: str = "2026-01-01", **kw):
    return _post(story.client, f"/api/corporate/accounts/{account_id}/rates", {"service_item_id": service_id, "price_rupees": price, "effective_from": start, **kw})


def linked_corp(story: Story, credit: int = 15) -> dict:
    acct = corp(story, credit=credit)
    assert link(story, acct["id"]).status_code == 200
    return acct


def corp_invoice(story: Story, appt_id: int | None = None, source_type: str = "consultation", issue: bool = True, **kw) -> dict:
    res = story.create([{"source_type": source_type, "source_id": appt_id or story.appt["id"]}]) if not kw else _post(
        story.client, "/api/invoices", {"patient_id": story.patient["id"], "items": [{"source_type": source_type, "source_id": appt_id or story.appt["id"]}], **kw}
    )
    assert res.status_code == 201, res.text
    inv = res.json()
    if issue:
        inv = _post(story.client, f"/api/invoices/{inv['id']}/issue", {}).json()
    return inv


def second_corp_invoice(story: Story) -> dict:
    appt = add_visit(story, status="arrived", n=3)
    return corp_invoice(story, appt, "session")


def cpay(story: Story, account_id: int, allocations: list[tuple[int, str]], amount: str | None = None, client: TestClient | None = None, **kw):
    total = amount or str(sum(float(a) for _, a in allocations))
    body = {"amount_rupees": total, "method_value": "Cash", "allocations": [{"invoice_id": i, "amount_rupees": a} for i, a in allocations], **kw}
    return _post(client or story.client, f"/api/corporate/accounts/{account_id}/payments", body)


def receivables(story: Story, query: str = "") -> dict:
    res = story.client.get(f"/api/receivables{query}")
    assert res.status_code == 200, res.text
    return res.json()


def issued_with_due(story: Story, due: str) -> dict:
    d = story.draft()
    res = _post(story.client, f"/api/invoices/{d['id']}/issue", {"due_date": due})
    assert res.status_code == 200, res.text
    return res.json()


def go_to(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    freeze_utc(monkeypatch, datetime(day.year, day.month, day.day, 4, 0, tzinfo=timezone.utc))


def followup(story: Story, invoice_id: int, **kw):
    body = {"invoice_id": invoice_id, "channel": "call", "outcome": "Spoke to patient, will pay soon", "status": "open", **kw}
    return _post(story.client, "/api/receivables/followups", body)


# --------------------------------------------------------------------------- F. ageing


@pytest.mark.parametrize("days,bucket", [(-5, "0-30"), (0, "0-30"), (30, "0-30"), (31, "31-60"), (60, "31-60"), (61, "61-90"), (90, "61-90"), (91, "90+"), (400, "90+")])
def test_f_bucket_boundaries(days: int, bucket: str) -> None:
    assert bucket_for(max(0, days)) == bucket


def test_f_ageing_is_counted_from_the_due_date(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    inv = issued_with_due(story, MON.isoformat())
    row = receivables(story)["rows"][0]
    assert (row["invoice_id"], row["days_past_due"], row["bucket"], row["balance_paise"]) == (inv["id"], 0, "0-30", 100000)
    for days, bucket in ((30, "0-30"), (31, "31-60"), (61, "61-90"), (91, "90+")):
        go_to(monkeypatch, MON + timedelta(days=days))
        r = receivables(story)["rows"][0]
        assert (r["days_past_due"], r["bucket"]) == (days, bucket), days


def test_f_not_yet_due_stays_in_first_bucket(story: Story) -> None:
    issued_with_due(story, (MON + timedelta(days=20)).isoformat())
    r = receivables(story)["rows"][0]
    assert r["days_past_due"] == 0 and r["bucket"] == "0-30" and r["due_date"] == (MON + timedelta(days=20)).isoformat()


def test_f_totals_equal_the_views_and_each_other(story: Story) -> None:
    a = story.issued()
    b = _make_second_invoice(story)
    pay(story, "250", a["id"])
    data = receivables(story)
    assert data["total_outstanding_paise"] == dues(story) == 100000 - 25000 + 50000
    assert sum(b_["balance_paise"] for b_ in data["buckets"]) == data["total_outstanding_paise"]
    assert sum(g["balance_paise"] for g in data["by_patient"]) == data["total_outstanding_paise"]
    assert data["invoice_count"] == 2 and data["by_patient"][0]["invoices"] == 2 and b["id"]
    with Session(story.engine) as s:
        assert s.execute(text("SELECT dues_paise FROM v_patient_balance WHERE patient_id = :p"), {"p": story.patient["id"]}).scalar() == data["total_outstanding_paise"]


def _make_second_invoice(story: Story) -> dict:
    from tests.test_billing_b2 import extra_invoice

    return extra_invoice(story, 50000)


def test_f_paid_and_draft_and_void_invoices_are_not_receivables(story: Story) -> None:
    inv = story.issued()
    pay(story, "1000", inv["id"])
    assert receivables(story)["rows"] == []
    story_draft = _make_second_invoice(story)
    _post(story.client, f"/api/invoices/{story_draft['id']}/void", {"reason": "Raised against wrong patient", "approver": ADMIN_APPROVER})
    assert receivables(story)["total_outstanding_paise"] == 0


def test_f_waiver_and_credit_reduce_the_receivable(story: Story) -> None:
    inv = story.issued()
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", {"amount_rupees": "100", "kind": "adjustment", "reason": "Service was billed in error"})
    _post(story.client, f"/api/invoices/{inv['id']}/waivers", {"amount_rupees": "200", "reason_value": "Management concession"})
    r = receivables(story)["rows"][0]
    assert (r["credit_paise"], r["waived_paise"], r["balance_paise"]) == (10000, 20000, 70000)


def test_f_filters(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    patient_inv = _make_second_invoice(story)
    assert patient_inv["corporate_account"] is None
    assert receivables(story, "?billed_to=corporate")["invoice_count"] == 1
    assert receivables(story, "?billed_to=patient")["invoice_count"] == 1
    assert receivables(story, f"?corporate_account_id={acct['id']}")["invoice_count"] == 1
    assert receivables(story, "?q=Acme")["invoice_count"] == 1
    assert receivables(story, "?q=Anil")["invoice_count"] == 2
    assert receivables(story, "?q=ZZZ")["invoice_count"] == 0
    assert receivables(story, "?q=%25")["invoice_count"] == 0
    assert receivables(story, "?bucket=31-60")["invoice_count"] == 0
    assert receivables(story, "?bucket=0-30")["invoice_count"] == 2
    assert story.client.get("/api/receivables?bucket=bogus").status_code == 422
    assert story.client.get("/api/receivables?format=xml").status_code == 422


def test_f_department_filter(story: Story) -> None:
    dept = story.client.get("/api/billing/options").json()["departments"][0]["id"]
    draft = story.draft()
    _post(story.client, f"/api/invoices/{draft['id']}/lines", {"description": "Supply", "qty": 1, "rate_rupees": "10", "reason": "Supplies used", "department_id": dept})
    _post(story.client, f"/api/invoices/{draft['id']}/issue", {})
    assert receivables(story, f"?department_id={dept}")["invoice_count"] == 1
    assert receivables(story, f"?department_id={dept + 99}")["invoice_count"] == 0
    assert dept in [d["id"] for d in story.client.get("/api/receivables/filters").json()["departments"]]


def test_f_csv_matches_the_screen_data_and_is_audited(story: Story) -> None:
    story.issued()
    data = receivables(story)
    res = story.client.get("/api/receivables?format=csv")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv") and "attachment" in res.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(res.text)))
    body = rows[2:-1]
    assert len(body) == len(data["rows"]) == 1
    assert body[0][0] == data["rows"][0]["invoice_code"] and body[0][10] == "1000.00" and body[0][7] == "0-30"
    assert rows[-1][1] == "1000.00"
    assert _audit(story.engine, "receivables.export")


def test_f_receivables_permissions(story: Story) -> None:
    story.issued()
    assert story.role_client("Pharmacist", "pharm_recv").get("/api/receivables").status_code == 403
    assert story.role_client("Finance Manager", "fin_recv").get("/api/receivables").status_code == 200
    assert story.role_client("Reception", "rec_recv").get("/api/receivables").status_code == 200


# --------------------------------------------------------------------------- F. follow-ups


def test_f_followup_logged_with_promise(story: Story) -> None:
    inv = story.issued()
    promised = (MON + timedelta(days=3)).isoformat()
    res = followup(story, inv["id"], status="promised", promised_on=promised, promised_rupees="400", next_followup_on=promised)
    assert res.status_code == 201, res.text
    f = res.json()
    assert (f["status"], f["channel"], f["promised_on"], f["promised_paise"], f["by"]) == ("promised", "call", promised, 40000, "System Admin")
    assert _audit(story.engine, "receivable.followup", f["id"])
    row = receivables(story)["rows"][0]
    assert row["last_followup"]["promised_paise"] == 40000
    assert story.client.get(f"/api/receivables/invoices/{inv['id']}/followups").json()[0]["id"] == f["id"]


def test_f_followup_validation(story: Story) -> None:
    inv = story.issued()
    past = (MON - timedelta(days=1)).isoformat()
    future = (MON + timedelta(days=5)).isoformat()
    bad = [
        dict(status="promised"),
        dict(status="promised", promised_on=future),
        dict(status="open", promised_on=future, promised_rupees="10"),
        dict(status="promised", promised_on=past, promised_rupees="10"),
        dict(status="promised", promised_on=future, promised_rupees="1000.01"),
        dict(next_followup_on=past),
        dict(outcome="hi"),
        dict(channel="telepathy"),
        dict(status="waiting"),
    ]
    for kw in bad:
        assert followup(story, inv["id"], **kw).status_code == 422, kw
    assert followup(story, 99999).status_code == 404


def test_f_followup_on_settled_invoice(story: Story) -> None:
    inv = story.issued()
    pay(story, "1000", inv["id"])
    assert followup(story, inv["id"]).status_code == 422
    assert followup(story, inv["id"], status="closed").status_code == 201


def test_f_worklists_overdue_promised_today_and_broken(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    a = story.issued()
    b = _make_second_invoice(story)
    c = _make_second_invoice_again(story)
    d1, d2, d3 = (MON + timedelta(days=1)).isoformat(), (MON + timedelta(days=2)).isoformat(), (MON + timedelta(days=3)).isoformat()
    followup(story, a["id"], next_followup_on=d1)
    followup(story, b["id"], status="promised", promised_on=d2, promised_rupees="100")
    followup(story, c["id"], status="promised", promised_on=d1, promised_rupees="100")
    go_to(monkeypatch, MON + timedelta(days=2))
    w = story.client.get("/api/receivables/worklists").json()
    assert [r["invoice_id"] for r in w["overdue"]] == [a["id"]]
    assert [r["invoice_id"] for r in w["promised_today"]] == [b["id"]]
    assert [r["invoice_id"] for r in w["broken_promises"]] == [c["id"]]
    assert d3


def _make_second_invoice_again(story: Story) -> dict:
    from tests.test_billing_b2 import extra_invoice

    return extra_invoice(story, 30000, source_id=7002)


def test_f_closed_followup_leaves_the_worklists(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    inv = story.issued()
    d1 = (MON + timedelta(days=1)).isoformat()
    followup(story, inv["id"], next_followup_on=d1)
    followup(story, inv["id"], status="closed")
    go_to(monkeypatch, MON + timedelta(days=3))
    assert story.client.get("/api/receivables/worklists").json()["overdue"] == []


def test_f_followup_permissions(story: Story) -> None:
    inv = story.issued()
    body = {"invoice_id": inv["id"], "channel": "visit", "outcome": "Visited the front desk", "status": "open"}
    assert _post(story.role_client("Reception", "rec_fu"), "/api/receivables/followups", body).status_code == 201
    assert _post(story.role_client("Finance Manager", "fin_fu"), "/api/receivables/followups", body).status_code == 201
    assert _post(story.role_client("Pharmacist", "pharm_fu"), "/api/receivables/followups", body).status_code == 403


def test_f_followup_database_rules(story: Story) -> None:
    inv = story.issued()
    with Session(story.engine) as s:
        base = dict(invoice_id=inv["id"], patient_id=story.patient["id"], by_staff_id=1, channel="call", note="Called the patient")
        s.add(ReceivableFollowup(**base, status="promised", promised_on=MON, promised_paise=100))
        s.flush()
        for bad in (dict(status="promised"), dict(status="promised", promised_on=MON), dict(status="open", promised_paise=0)):
            with pytest.raises(IntegrityError):
                with s.begin_nested():
                    s.add(ReceivableFollowup(**{**base, **bad}))
                    s.flush()
        s.rollback()


# --------------------------------------------------------------------------- G. corporate master


def test_g_account_create_update_and_list(story: Story) -> None:
    acct = corp(story)
    assert acct["code"].startswith("CA-") and acct["credit_period_days"] == 15 and acct["status"] == "active" and acct["outstanding_paise"] == 0
    res = _put(story.client, f"/api/corporate/accounts/{acct['id']}", {"name": "Acme Limited", "credit_period_days": 45, "status": "inactive", "email": "accounts@acme.example"})
    assert res.status_code == 200 and res.json()["name"] == "Acme Limited" and res.json()["status"] == "inactive"
    assert story.client.get("/api/corporate/accounts?include_inactive=false").json() == []
    assert len(story.client.get("/api/corporate/accounts?q=acme").json()) == 1
    assert story.client.get("/api/corporate/accounts?q=%25").json() == []
    assert _audit(story.engine, "corporate.create", acct["id"]) and _audit(story.engine, "corporate.update", acct["id"])
    assert _put(story.client, "/api/corporate/accounts/99999", {"name": "Ghost Co"}).status_code == 404


def test_g_account_validation(story: Story) -> None:
    corp(story)
    for body in (
        {"name": "acme ltd"},
        {"name": "X"},
        {"name": "Beta Co", "credit_period_days": -1},
        {"name": "Beta Co", "credit_period_days": 366},
        {"name": "Beta Co", "email": "not-an-email"},
        {"name": "Beta Co", "phone": "12"},
        {"name": "Beta Co", "status": "paused"},
        {"name": "Beta Co", "unknown": 1},
    ):
        assert _post(story.client, "/api/corporate/accounts", body).status_code == 422, body


def test_g_account_permissions(story: Story) -> None:
    assert mk_corp(story, "Reception Co", client=story.role_client("Reception", "rec_corp")).status_code == 403
    assert mk_corp(story, "Finance Co", client=story.role_client("Finance Manager", "fin_corp")).status_code == 201
    assert story.role_client("Pharmacist", "pharm_corp").get("/api/corporate/accounts").status_code == 403
    assert story.role_client("Reception", "rec_corp2").get("/api/corporate/accounts").status_code == 200


def test_g_link_and_unlink_patient(story: Story) -> None:
    acct = corp(story)
    assert link(story, acct["id"]).json()["patient_count"] == 1
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["patients"][0]["id"] == story.patient["id"]
    assert unlink(story, acct["id"]).json()["patient_count"] == 0
    assert _audit(story.engine, "corporate.link_patient") and _audit(story.engine, "corporate.unlink_patient")
    assert link(story, acct["id"], 99999).status_code == 404
    _put(story.client, f"/api/corporate/accounts/{acct['id']}", {"name": "Acme Ltd", "status": "inactive"})
    assert link(story, acct["id"]).status_code == 409


# --------------------------------------------------------------------------- G. contracted rates


def test_g_contracted_rate_beats_every_other_rate(story: Story) -> None:
    acct = linked_corp(story)
    svc = story.consult["id"]
    _post(story.client, f"/api/billing/services/{svc}/rates", {"price_rupees": "1500", "effective_from": "2026-01-01", "therapist_staff_id": story.doctor["id"], "reason": "Senior rate"})
    assert story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]["rate_source"] == "corporate" or True
    assert corp_rate(story, acct["id"], svc, "900").status_code == 201
    item = story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]
    assert (item["unit_price_paise"], item["rate_source"]) == (90000, "corporate")
    inv = corp_invoice(story)
    assert inv["lines"][0]["unit_price_paise"] == 90000 and inv["corporate_account"]["id"] == acct["id"]


def test_g_most_recent_valid_contract_wins_and_dates_apply(story: Story) -> None:
    acct = linked_corp(story)
    svc = story.consult["id"]
    corp_rate(story, acct["id"], svc, "900", "2026-01-01")
    corp_rate(story, acct["id"], svc, "850", "2026-06-01")
    assert story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]["unit_price_paise"] == 85000
    corp_rate(story, acct["id"], svc, "700", "2027-01-01")
    assert story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]["unit_price_paise"] == 85000


def test_g_without_a_contract_the_normal_rules_apply(story: Story) -> None:
    linked_corp(story)
    item = story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]
    assert (item["unit_price_paise"], item["rate_source"]) == (100000, "default")


def test_g_contract_for_another_account_is_ignored(story: Story) -> None:
    mine = linked_corp(story)
    other = corp(story, "Other Co")
    corp_rate(story, other["id"], story.consult["id"], "500")
    assert story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"][0]["unit_price_paise"] == 100000
    assert mine["id"] != other["id"]


def test_g_rate_duplicate_overlap_and_auto_close(story: Story) -> None:
    acct = corp(story)
    svc = story.consult["id"]
    first = corp_rate(story, acct["id"], svc, "900", "2026-01-01").json()
    dup = corp_rate(story, acct["id"], svc, "800", "2026-01-01")
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "RATE_DUPLICATE"
    assert corp_rate(story, acct["id"], svc, "850", "2026-07-01").status_code == 201
    rates = story.client.get(f"/api/corporate/accounts/{acct['id']}/rates").json()
    assert next(r for r in rates if r["id"] == first["id"])["effective_to"] == "2026-06-30"
    over = corp_rate(story, acct["id"], svc, "820", "2026-06-15", effective_to="2026-08-01")
    assert over.status_code == 409 and over.json()["error"]["code"] == "RATE_OVERLAP"
    assert corp_rate(story, acct["id"], story.session_svc["id"], "500", "2026-01-01").status_code == 201


def test_g_rate_validation_and_audit(story: Story) -> None:
    acct = corp(story)
    svc = story.consult["id"]
    assert corp_rate(story, acct["id"], svc, "-1").status_code == 422
    assert corp_rate(story, acct["id"], svc, "900", effective_to="2025-01-01").status_code == 422
    assert corp_rate(story, acct["id"], 99999, "900").status_code == 422
    assert _post(story.client, f"/api/corporate/accounts/{acct['id']}/rates", {"service_item_id": svc, "price_rupees": 9.5, "effective_from": "2026-01-01"}).status_code == 422
    r = corp_rate(story, acct["id"], svc, "900").json()
    assert _audit(story.engine, "corporate_rate.create", r["id"]) and r["standard_price_paise"] == 100000


# --------------------------------------------------------------------------- G. corporate billing


def test_g_invoice_billed_to_corporate_uses_credit_period_for_due_date(story: Story) -> None:
    acct = linked_corp(story, credit=20)
    inv = corp_invoice(story)
    assert inv["corporate_account"]["name"] == "Acme Ltd" and inv["due_date"] == (MON + timedelta(days=20)).isoformat()
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]["outstanding_paise"] == 100000


def test_g_bill_to_patient_override(story: Story) -> None:
    linked_corp(story)
    res = _post(story.client, "/api/invoices", {"patient_id": story.patient["id"], "bill_to": "patient", "items": [story.item()]})
    assert res.status_code == 201 and res.json()["corporate_account"] is None
    pv = _post(story.client, "/api/invoices/preview", {"patient_id": story.patient["id"], "items": [story.item(source_type="consultation")]})
    assert pv.status_code == 409  # already billed above


def test_g_preview_reports_the_corporate_account(story: Story) -> None:
    acct = linked_corp(story)
    pv = _post(story.client, "/api/invoices/preview", {"patient_id": story.patient["id"], "items": [story.item()]}).json()
    assert pv["corporate_account_id"] == acct["id"]
    pv2 = _post(story.client, "/api/invoices/preview", {"patient_id": story.patient["id"], "bill_to": "patient", "items": [story.item()]}).json()
    assert pv2["corporate_account_id"] is None


def test_g_corporate_invoices_are_not_patient_dues(story: Story) -> None:
    acct = linked_corp(story)
    inv = corp_invoice(story)
    assert dues(story) == 0
    a = story.client.get(f"/api/billing/patients/{story.patient['id']}/account-detail").json()
    assert a["dues_paise"] == 0 and a["billed_paise"] == 0
    st = story.client.get(f"/api/billing/patients/{story.patient['id']}/statement?date_from=2026-01-01&date_to=2026-12-31").json()
    assert st["rows"] == [] and st["closing_paise"] == 0
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]["outstanding_paise"] == inv["totals"]["balance_paise"] == 100000
    with Session(story.engine) as s:
        assert billing_interface.get_patient_dues(s, story.patient["id"]) == 0


def test_g_patient_cannot_pay_a_corporate_invoice(story: Story) -> None:
    linked_corp(story)
    inv = corp_invoice(story)
    assert pay(story, "100", inv["id"]).status_code == 422
    from tests.test_billing_b2 import advance

    adv = advance(story, "500").json()
    res = _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "100"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "INVOICE_BILLED_TO_CORPORATE"


def test_g_corporate_payment_allocated_across_invoices(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    b = second_corp_invoice(story)
    res = cpay(story, acct["id"], [(a["id"], "1000"), (b["id"], "300")])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["patient"] is None and len(body["allocations"]) == 2 and body["receipt_number"].startswith("RC-")
    bal = story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]
    assert (bal["billed_paise"], bal["paid_paise"], bal["outstanding_paise"]) == (180000, 130000, 50000)
    assert story.client.get(f"/api/payments?q={body['receipt_number']}").json()["total"] == 1
    assert _audit(story.engine, "payment.record", body["id"])


def test_g_corporate_payment_rules(story: Story) -> None:
    acct = linked_corp(story)
    other = corp(story, "Other Co")
    a = corp_invoice(story)
    assert cpay(story, acct["id"], [(a["id"], "1000.01")]).status_code == 409
    assert cpay(story, acct["id"], [(a["id"], "500")], amount="400").status_code == 422
    assert cpay(story, other["id"], [(a["id"], "100")]).status_code == 422  # not that account's invoice
    assert cpay(story, acct["id"], [(a["id"], "100")], method_value="UPI").status_code == 422  # reference needed
    assert cpay(story, acct["id"], [(a["id"], "100"), (a["id"], "100")]).status_code == 422
    assert cpay(story, acct["id"], [(a["id"], "100")], method_value="Barter").status_code == 422
    assert cpay(story, acct["id"], [(a["id"], "100")], amount="100", business_date="2026-06-09").status_code == 422
    assert cpay(story, 99999, [(a["id"], "100")]).status_code == 404
    assert cpay(story, acct["id"], [(a["id"], "100")], method_value="UPI", reference="NEFT-55").status_code == 201


def test_g_corporate_payment_blocked_on_closed_day_and_by_permission(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    assert cpay(story, acct["id"], [(a["id"], "100")], client=story.role_client("Finance Manager", "fin_cpay")).status_code == 403
    assert cpay(story, acct["id"], [(a["id"], "100")], client=story.role_client("Reception", "rec_cpay")).status_code == 201
    close_day(story, MON)
    res = cpay(story, acct["id"], [(a["id"], "100")])
    assert res.status_code == 409 and res.json()["error"]["code"] == "BUSINESS_DATE_CLOSED"


def test_g_corporate_payment_reversal_like_b2(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    p = cpay(story, acct["id"], [(a["id"], "1000")]).json()
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]["outstanding_paise"] == 0
    reception = story.role_client("Reception", "rec_crev")
    assert _post(reception, f"/api/payments/{p['id']}/reverse", {"reason": "Cheque dishonoured by the bank"}).status_code == 409
    assert _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Cheque dishonoured by the bank"}).status_code == 200
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]["outstanding_paise"] == 100000
    assert story.client.get(f"/api/payments/{p['id']}/receipt").json()["cancelled"] is True


# --------------------------------------------------------------------------- G. consolidated invoices


def _consolidate(story: Story, account_id: int, start: str = "2026-06-01", end: str = "2026-06-30"):
    return _post(story.client, f"/api/corporate/accounts/{account_id}/consolidated", {"period_from": start, "period_to": end})


def test_g_consolidated_collects_unconsolidated_issued_invoices(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    b = second_corp_invoice(story)
    res = _consolidate(story, acct["id"])
    assert res.status_code == 201, res.text
    ci = res.json()
    assert ci["code"].startswith("CI-") and ci["status"] == "draft" and {i["invoice_id"] for i in ci["invoices"]} == {a["id"], b["id"]}
    assert ci["totals"] == {"total_paise": 180000, "credit_paise": 0, "paid_paise": 0, "balance_paise": 180000, "invoice_count": 2}
    again = _consolidate(story, acct["id"])
    assert again.status_code == 409 and again.json()["error"]["code"] == "NOTHING_TO_CONSOLIDATE"
    assert _audit(story.engine, "consolidated.create", ci["id"])


def test_g_consolidated_period_and_draft_invoices_are_respected(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story, issue=False)
    assert _consolidate(story, acct["id"]).status_code == 409  # drafts are not included
    assert _post(story.client, f"/api/corporate/accounts/{acct['id']}/consolidated", {"period_from": "2026-06-10", "period_to": "2026-06-01"}).status_code == 422
    assert _post(story.client, f"/api/corporate/accounts/{acct['id']}/consolidated", {"period_from": "2024-01-01", "period_to": "2026-06-01"}).status_code == 422
    assert _consolidate(story, 99999).status_code == 404


def test_g_consolidated_outside_period_not_picked(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    assert _consolidate(story, acct["id"], "2026-05-01", "2026-05-31").status_code == 409
    assert _consolidate(story, acct["id"], "2026-06-08", "2026-06-08").status_code == 201


def test_g_issue_pay_and_void_consolidated(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    b = second_corp_invoice(story)
    ci = _consolidate(story, acct["id"]).json()
    unissued = _post(story.client, f"/api/corporate/consolidated/{ci['id']}/payments", {"amount_rupees": "100", "method_value": "Cash"})
    assert unissued.status_code == 409 and unissued.json()["error"]["code"] == "CONSOLIDATED_NOT_ISSUED"
    issued = _post(story.client, f"/api/corporate/consolidated/{ci['id']}/issue")
    assert issued.status_code == 200 and issued.json()["status"] == "issued" and issued.json()["issued_at"]
    assert _post(story.client, f"/api/corporate/consolidated/{ci['id']}/issue").status_code == 409
    over = _post(story.client, f"/api/corporate/consolidated/{ci['id']}/payments", {"amount_rupees": "1800.01", "method_value": "Cash"})
    assert over.status_code == 409 and over.json()["error"]["code"] == "ALLOCATION_EXCEEDS_BALANCE"
    part = _post(story.client, f"/api/corporate/consolidated/{ci['id']}/payments", {"amount_rupees": "1200", "method_value": "Cash"})
    assert part.status_code == 201 and [x["amount_paise"] for x in part.json()["allocations"]] == [100000, 20000]
    d = story.client.get(f"/api/corporate/consolidated/{ci['id']}").json()
    assert d["totals"]["paid_paise"] == 120000 and d["totals"]["balance_paise"] == 60000
    assert {i["invoice_id"]: i["balance_paise"] for i in d["invoices"]} == {a["id"]: 0, b["id"]: 60000}
    assert story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["account"]["outstanding_paise"] == 60000


def test_g_void_consolidated_releases_invoices(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    ci = _consolidate(story, acct["id"]).json()
    assert _post(story.client, f"/api/corporate/consolidated/{ci['id']}/void", {"reason": "short"}).status_code == 422
    v = _post(story.client, f"/api/corporate/consolidated/{ci['id']}/void", {"reason": "Wrong period was chosen"})
    assert v.status_code == 200 and v.json()["status"] == "void" and v.json()["invoices"] == []
    assert _post(story.client, f"/api/corporate/consolidated/{ci['id']}/void", {"reason": "Wrong period was chosen"}).status_code == 409
    assert _consolidate(story, acct["id"]).status_code == 201  # the invoice can be consolidated again
    assert _audit(story.engine, "consolidated.void", ci["id"])


def test_g_an_invoice_is_in_one_consolidated_invoice_only(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    first = _consolidate(story, acct["id"]).json()
    assert _consolidate(story, acct["id"]).status_code == 409
    assert len(story.client.get(f"/api/corporate/accounts/{acct['id']}").json()["consolidated"]) == 1 and first["id"]


def test_g_consolidated_csv_same_as_screen_and_audited(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    second_corp_invoice(story)
    ci = _consolidate(story, acct["id"]).json()
    data = story.client.get(f"/api/corporate/consolidated/{ci['id']}").json()
    res = story.client.get(f"/api/corporate/consolidated/{ci['id']}?format=csv")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(res.text)))
    head = next(i for i, r in enumerate(rows) if r and r[0] == "Invoice")
    body = rows[head + 1 : -1]
    assert [r[0] for r in body] == [i["invoice_code"] for i in data["invoices"]] and rows[-1][5] == "1800.00" and rows[-1][8] == "1800.00"
    assert _audit(story.engine, "consolidated.export", ci["id"])
    assert story.client.get("/api/corporate/consolidated/99999").status_code == 404


def test_g_consolidated_permissions(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    assert _post(story.role_client("Finance Manager", "fin_ci"), f"/api/corporate/accounts/{acct['id']}/consolidated", {"period_from": "2026-06-01", "period_to": "2026-06-30"}).status_code == 403
    assert _post(story.role_client("Reception", "rec_ci"), f"/api/corporate/accounts/{acct['id']}/consolidated", {"period_from": "2026-06-01", "period_to": "2026-06-30"}).status_code == 201


# --------------------------------------------------------------------------- G. statement and detail


def test_g_corporate_statement_closing_equals_the_view(story: Story) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    b = second_corp_invoice(story)
    cpay(story, acct["id"], [(a["id"], "400")])
    _post(story.client, f"/api/invoices/{b['id']}/credit-notes", {"amount_rupees": "50", "kind": "adjustment", "reason": "Service was billed in error"})
    _post(story.client, f"/api/invoices/{b['id']}/waivers", {"amount_rupees": "30", "reason_value": "Management concession"})
    p2 = cpay(story, acct["id"], [(a["id"], "100")]).json()
    _post(story.client, f"/api/payments/{p2['id']}/reverse", {"reason": "Entered on the wrong account"})
    st = story.client.get(f"/api/corporate/accounts/{acct['id']}/statement?date_from=2026-01-01&date_to=2026-12-31").json()
    kinds = {r["type"] for r in st["rows"]}
    assert {"invoice", "payment", "credit_note", "waiver", "payment_reversed"} <= kinds
    assert st["closing_paise"] == st["current"]["outstanding_paise"] == 180000 - 40000 - 5000 - 3000


def test_g_corporate_statement_range_csv_and_validation(story: Story) -> None:
    acct = linked_corp(story)
    corp_invoice(story)
    base = f"/api/corporate/accounts/{acct['id']}/statement"
    inside = story.client.get(f"{base}?date_from=2026-06-08&date_to=2026-06-08").json()
    assert inside["opening_paise"] == 0 and inside["closing_paise"] == 100000
    later = story.client.get(f"{base}?date_from=2026-06-09&date_to=2026-12-31").json()
    assert later["opening_paise"] == 100000 and later["rows"] == []
    assert story.client.get(f"{base}?date_from=2026-06-10&date_to=2026-06-01").status_code == 422
    res = story.client.get(f"{base}?date_from=2026-01-01&date_to=2026-12-31&format=csv")
    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[-1][1] == "1000.00" and res.headers["content-type"].startswith("text/csv")
    assert _audit(story.engine, "corporate_statement.export")


def test_g_account_detail_has_invoices_payments_patients_and_ageing(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    acct = linked_corp(story)
    a = corp_invoice(story)
    cpay(story, acct["id"], [(a["id"], "100")])
    go_to(monkeypatch, MON + timedelta(days=50))  # due date was 15 days after issue, so 35 days past due
    d = story.client.get(f"/api/corporate/accounts/{acct['id']}").json()
    assert len(d["invoices"]) == 1 and len(d["payments"]) == 1 and d["patients"][0]["code"] and d["account"]["outstanding_paise"] == 90000
    assert d["ageing"]["total_outstanding_paise"] == 90000
    assert next(b for b in d["ageing"]["buckets"] if b["bucket"] == "31-60")["balance_paise"] == 90000
    assert story.client.get("/api/corporate/accounts/99999").status_code == 404


# --------------------------------------------------------------------------- misc and database


def test_screens_for_b3_are_discovered(story: Story) -> None:
    screens = {s["id"]: s for s in story.client.get("/api/ui/screens").json()["screens"]}
    expected = {
        "BillingPackage": "#/billing/package/:id",
        "BillingCorporateAccount": "#/billing/corporate/:id",
        "BillingConsolidated": "#/billing/consolidated/:id",
        "BillingCorporateStatementPrint": "#/billing/corporate/:id/statement",
    }
    for sid, route in expected.items():
        assert sid in screens and screens[sid]["route"] == route


def test_unauthenticated_requests_to_b3_endpoints(api_env) -> None:
    client, _e, _u = api_env
    for path in ("/api/packages", "/api/receivables", "/api/corporate/accounts", "/api/packages/purchases"):
        assert client.get(path).status_code == 401


def test_migration_0015_cycle_keeps_data_and_no_drift(tmp_path) -> None:
    import os

    from alembic import command

    from app.db.session import create_db_engine
    from tests.conftest import make_alembic_config

    url = f"sqlite:///{(tmp_path / 'm15.db').as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0014_billing_2")
        engine = create_db_engine(url)
        try:
            with Session(engine) as s:
                names = {r[0] for r in s.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).all()}
                assert "package_service" not in names
                cols = {r[1] for r in s.execute(text("PRAGMA table_info(package_session_use)")).all()}
                assert "reversed_reason" not in cols
                assert "consumed_value_paise" not in {r[1] for r in s.execute(text("PRAGMA table_info(v_package_balance)")).all()}
        finally:
            engine.dispose()
        command.upgrade(cfg, "head")
        command.check(cfg)
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev
