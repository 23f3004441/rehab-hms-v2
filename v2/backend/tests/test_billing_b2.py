"""Billing B-2 tests: payments, receipts, advances, reversals, refunds, waivers, registration fee, manual lines, lockout, statement."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import build_user_context
from app.models.billing import CreditApplication, DayClose, InvoiceWaiver, Payment, PaymentAllocation, Refund, RefundRequest
from app.models.foundation import AuditLog, Permission, Role, Setting, Staff, UserAccount
from app.services import billing_interface
from tests.factories import CSRF_HEADERS, api_login, create_staff_with_role, freeze_utc
from tests.test_billing_b1 import (
    ADMIN_APPROVER,
    MON,
    Story,
    _audit,
    _cn,
    _login_as,
    _make_service,
    _post,
    _set_setting,
)


@pytest.fixture()
def story(api_env, monkeypatch):
    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


# --------------------------------------------------------------------------- helpers


def pay_body(story: Story, amount: str, invoice_id: int | None = None, *, method: str = "Cash", reference: str | None = None, **kw) -> dict:
    body = {"patient_id": story.patient["id"], "kind": "payment", "amount_rupees": amount, "method_value": method}
    if invoice_id is not None:
        body["allocations"] = [{"invoice_id": invoice_id, "amount_rupees": amount}]
    if reference:
        body["reference"] = reference
    body.update(kw)
    return body


def pay(story: Story, amount: str, invoice_id: int, client: TestClient | None = None, **kw):
    return _post(client or story.client, "/api/payments", pay_body(story, amount, invoice_id, **kw))


def advance(story: Story, amount: str, client: TestClient | None = None, **kw):
    body = {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": amount, "method_value": "Cash", **kw}
    return _post(client or story.client, "/api/payments", body)


def inv_detail(story: Story, invoice_id: int) -> dict:
    return story.client.get(f"/api/invoices/{invoice_id}").json()


def acct(story: Story) -> dict:
    return story.client.get(f"/api/billing/patients/{story.patient['id']}/account-detail").json()


def extra_invoice(story: Story, price_paise: int, source_id: int = 7001) -> dict:
    """Second issued invoice for the same patient, built through add_invoice_line (the module contract)."""
    with Session(story.engine) as s:
        staff = s.scalar(select(Staff).where(Staff.id == 1))
        account = s.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
        ctx = build_user_context(s, session_id=0, account=account, staff=staff)
        billing_interface.add_invoice_line(
            s, ctx, patient_id=story.patient["id"], episode_id=None, source_type="manual", source_id=source_id,
            description="Extra charge", qty=1, unit_price_paise=price_paise,
        )
        s.commit()
        draft_id = s.scalar(text("SELECT MAX(id) FROM invoice WHERE status = 'draft'"))
    res = _post(story.client, f"/api/invoices/{draft_id}/issue", {})
    assert res.status_code == 200, res.text
    return res.json()


def dues(story: Story) -> int:
    with Session(story.engine) as s:
        return billing_interface.get_patient_dues(s, story.patient["id"])


def advance_held(story: Story) -> int:
    with Session(story.engine) as s:
        return billing_interface.get_patient_account(s, story.patient["id"]).advance_held_paise


def statement(story: Story, d_from: str = "2026-01-01", d_to: str = "2026-12-31") -> dict:
    res = story.client.get(f"/api/billing/patients/{story.patient['id']}/statement?date_from={d_from}&date_to={d_to}")
    assert res.status_code == 200, res.text
    return res.json()


def assert_everywhere(story: Story, invoice_id: int | None = None) -> None:
    """The same dues and advance on the account screen, the interface, the statement and the invoice."""
    a = acct(story)
    assert a["dues_paise"] == dues(story)
    assert a["advance_held_paise"] == advance_held(story)
    st = statement(story)
    assert st["closing_paise"] == st["current"]["net_paise"] == a["dues_paise"] - a["advance_held_paise"]
    if invoice_id is not None:
        inv = next(i for i in a["invoices"] if i["id"] == invoice_id)
        assert inv["balance_paise"] == inv_detail(story, invoice_id)["totals"]["balance_paise"]


def fail_approver(client: TestClient, story: Story, n: int, username: str = "admin") -> list:
    out = []
    for _ in range(n):
        out.append(
            _post(client, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Trying wrong password", "approver": {"username": username, "password": "wrong"}})
        )
    return out


def _first_payment_id(story: Story) -> int:
    with Session(story.engine) as s:
        return s.scalar(select(Payment.id).limit(1))


def close_day(story: Story, day: date) -> None:
    with Session(story.engine) as s:
        branch_id = s.scalar(text("SELECT id FROM branch LIMIT 1"))
        s.add(DayClose(branch_id=branch_id, business_date=day, expected_cash_paise=0, counted_cash_paise=0, variance_paise=0, closed_by_staff_id=1, status="closed"))
        s.commit()


# --------------------------------------------------------------------------- A. payments


def test_a_full_payment_clears_invoice_and_issues_receipt(story: Story) -> None:
    inv = story.issued()
    res = pay(story, "1000", inv["id"])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["receipt_number"].startswith("RC-") and body["kind"] == "payment" and body["status"] == "valid"
    assert body["allocations"] == [{"invoice_id": inv["id"], "invoice_code": inv["code"], "amount_paise": 100000}]
    d = inv_detail(story, inv["id"])
    assert (d["totals"]["paid_paise"], d["totals"]["balance_paise"], d["payment_status"]) == (100000, 0, "paid")
    assert d["payments"][0]["receipt_number"] == body["receipt_number"]
    assert_everywhere(story, inv["id"])


def test_a_part_payment_then_the_rest(story: Story) -> None:
    inv = story.issued()
    assert pay(story, "400", inv["id"]).status_code == 201
    d = inv_detail(story, inv["id"])
    assert (d["totals"]["balance_paise"], d["payment_status"]) == (60000, "partially_paid")
    assert dues(story) == 60000
    assert pay(story, "600", inv["id"], method="UPI", reference="UPI-123").status_code == 201
    assert inv_detail(story, inv["id"])["payment_status"] == "paid" and dues(story) == 0
    assert_everywhere(story, inv["id"])


def test_a_non_cash_needs_reference_and_mode_must_be_listed(story: Story) -> None:
    inv = story.issued()
    assert pay(story, "100", inv["id"], method="UPI").status_code == 422
    assert pay(story, "100", inv["id"], method="Cheque").status_code == 422
    assert pay(story, "100", inv["id"], method="Cheque", reference="CHQ 004455").status_code == 201
    assert pay(story, "100", inv["id"], method="Barter").status_code == 422
    assert pay(story, "100", inv["id"]).status_code == 201  # cash needs no reference


def test_a_allocation_above_balance_is_refused_and_writes_nothing(story: Story) -> None:
    inv = story.issued()
    res = pay(story, "1000.01", inv["id"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "ALLOCATION_EXCEEDS_BALANCE"
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM payment")) == 0
    pay(story, "700", inv["id"])
    assert pay(story, "300.01", inv["id"]).status_code == 409


def test_a_payment_amount_must_match_allocations(story: Story) -> None:
    inv = story.issued()
    body = pay_body(story, "500", inv["id"])
    body["allocations"][0]["amount_rupees"] = "400"
    assert _post(story.client, "/api/payments", body).status_code == 422
    assert _post(story.client, "/api/payments", pay_body(story, "500")).status_code == 422  # no allocations


@pytest.mark.parametrize("bad", ["0", "-5", "abc", "10.555", ""])
def test_a_bad_amounts_are_rejected(story: Story, bad: str) -> None:
    inv = story.issued()
    assert _post(story.client, "/api/payments", pay_body(story, bad, inv["id"])).status_code == 422


def test_a_float_amount_is_rejected(story: Story) -> None:
    inv = story.issued()
    body = pay_body(story, "5", inv["id"])
    body["amount_rupees"] = 5.5
    assert _post(story.client, "/api/payments", body).status_code == 422


def test_a_payment_only_on_own_issued_invoices(story: Story) -> None:
    draft = story.draft()
    assert pay(story, "10", draft["id"]).status_code == 422
    _post(story.client, f"/api/invoices/{draft['id']}/void", {"reason": "Created by mistake today"})
    assert pay(story, "10", draft["id"]).status_code == 422
    from tests.factories import create_patient_api

    other = create_patient_api(story.client, full_name="Other Person", phone="9876500000", aadhaar="3456 7890 1234")
    body = pay_body(story, "10", 1)
    body["patient_id"] = other["id"]
    assert _post(story.client, "/api/payments", body).status_code == 422


def test_a_duplicate_invoice_in_allocations_refused(story: Story) -> None:
    inv = story.issued()
    body = pay_body(story, "200", inv["id"])
    body["allocations"] = [{"invoice_id": inv["id"], "amount_rupees": "100"}, {"invoice_id": inv["id"], "amount_rupees": "100"}]
    assert _post(story.client, "/api/payments", body).status_code == 422


def test_a_one_payment_across_many_invoices(story: Story) -> None:
    a = story.issued()
    b = extra_invoice(story, 50000)
    body = pay_body(story, "1200")
    body["allocations"] = [{"invoice_id": a["id"], "amount_rupees": "1000"}, {"invoice_id": b["id"], "amount_rupees": "200"}]
    res = _post(story.client, "/api/payments", body)
    assert res.status_code == 201, res.text
    assert len(res.json()["allocations"]) == 2
    assert inv_detail(story, a["id"])["totals"]["balance_paise"] == 0
    assert inv_detail(story, b["id"])["totals"]["balance_paise"] == 30000
    assert dues(story) == 30000
    assert_everywhere(story)


def test_a_advance_is_held_and_not_allocated(story: Story) -> None:
    res = advance(story, "700")
    assert res.status_code == 201 and res.json()["kind"] == "advance_deposit" and res.json()["unallocated_paise"] == 70000
    assert advance_held(story) == 70000 and dues(story) == 0
    bad = advance(story, "100", allocations=[{"invoice_id": 1, "amount_rupees": "100"}])
    assert bad.status_code == 422
    assert_everywhere(story)


def test_a_apply_advance_to_invoice(story: Story) -> None:
    inv = story.issued()
    adv = advance(story, "700").json()
    res = _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "250"})
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["totals"]["paid_paise"] == 25000 and d["totals"]["balance_paise"] == 75000
    assert d["advance_applications"][0]["receipt_number"] == adv["receipt_number"]
    assert advance_held(story) == 45000 and dues(story) == 75000
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM credit_application")) == 1
    assert_everywhere(story, inv["id"])


def test_a_apply_advance_limits(story: Story) -> None:
    inv = story.issued()
    adv = advance(story, "300").json()
    over_held = _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "300.01"})
    assert over_held.status_code == 409 and over_held.json()["error"]["code"] == "ADVANCE_EXCEEDS_HELD"
    big = advance(story, "5000").json()
    over_bal = _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": big["id"], "amount_rupees": "1000.01"})
    assert over_bal.status_code == 409 and over_bal.json()["error"]["code"] == "ALLOCATION_EXCEEDS_BALANCE"
    normal = pay(story, "10", inv["id"]).json()
    assert _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": normal["id"], "amount_rupees": "5"}).status_code == 422


def test_a_apply_advance_in_pieces_until_used_up(story: Story) -> None:
    inv = story.issued()
    adv = advance(story, "500").json()
    for amount in ("200", "300"):
        assert _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": amount}).status_code == 200
    assert advance_held(story) == 0 and dues(story) == 50000
    assert _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "1"}).status_code == 409


def test_a_closed_business_date_blocks_payment_with_clear_error(story: Story) -> None:
    inv = story.issued()
    close_day(story, MON)
    res = pay(story, "100", inv["id"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "BUSINESS_DATE_CLOSED" and "closed" in res.json()["error"]["message"]
    assert advance(story, "100").status_code == 409
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM payment")) == 0


def test_a_back_dated_payment_rules(story: Story) -> None:
    inv = story.issued()
    ok = pay(story, "100", inv["id"], business_date="2026-06-05")
    assert ok.status_code == 201 and ok.json()["business_date"] == "2026-06-05"
    assert pay(story, "100", inv["id"], business_date="2026-06-09").status_code == 422  # future
    assert pay(story, "100", inv["id"], business_date="2026-04-01").status_code == 422  # too old
    close_day(story, date(2026, 6, 6))
    assert pay(story, "100", inv["id"], business_date="2026-06-06").status_code == 409


def test_a_payments_cannot_be_edited_or_deleted(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    for method in ("put", "patch", "delete"):
        res = getattr(story.client, method)(f"/api/payments/{p['id']}", headers=CSRF_HEADERS, **({} if method == "delete" else {"json": {}}))
        assert res.status_code in (404, 405)


def test_a_payment_list_filters_and_pages(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"], method="UPI", reference="U1")
    pay(story, "100", inv["id"])
    adv = advance(story, "50").json()
    pay_id = pay(story, "100", inv["id"]).json()["id"]
    _post(story.client, f"/api/payments/{pay_id}/reverse", {"reason": "Entered on wrong invoice"})
    data = story.client.get("/api/payments").json()
    assert data["total"] == 4 and data["page_size"] == 25
    assert story.client.get("/api/payments?status=reversed").json()["total"] == 1
    assert story.client.get("/api/payments?method=UPI").json()["total"] == 1
    assert story.client.get("/api/payments?kind=advance_deposit").json()["total"] == 1
    assert story.client.get(f"/api/payments?patient_id={story.patient['id']}").json()["total"] == 4
    assert story.client.get("/api/payments?date_from=2026-06-09").json()["total"] == 0
    assert story.client.get(f"/api/payments?q={adv['receipt_number']}").json()["total"] == 1
    assert story.client.get("/api/payments?q=%25").json()["total"] == 0
    assert story.client.get("/api/payments?page_size=26").status_code == 422
    assert story.client.get("/api/payments?status=bogus").status_code == 422


def test_a_payment_permissions(story: Story) -> None:
    inv = story.issued()
    reception = story.role_client("Reception", "rec_pay")
    assert pay(story, "100", inv["id"], client=reception).status_code == 201
    assert story.role_client("Pharmacist", "pharm_pay").get("/api/payments").status_code == 403
    finance = story.role_client("Finance Manager", "fin_pay")
    assert finance.get("/api/payments").status_code == 200
    assert pay(story, "100", inv["id"], client=finance).status_code == 403


def test_a_payment_is_audited(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"], method="UPI", reference="U-9").json()
    entry = _audit(story.engine, "payment.record", p["id"])[0]
    assert entry.after_json["amount_paise"] == 10000 and entry.after_json["reference"] == "U-9" and entry.patient_id == story.patient["id"]


# --------------------------------------------------------------------------- A. reversal


def test_a_reversal_needs_approver_for_reception(story: Story) -> None:
    inv = story.issued()
    reception = story.role_client("Reception", "rec_rev")
    p = pay(story, "300", inv["id"], client=reception).json()
    body = {"reason": "Cheque bounced at the bank"}
    refused = _post(reception, f"/api/payments/{p['id']}/reverse", body)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "PAYMENT_REVERSAL_APPROVAL_REQUIRED"
    assert inv_detail(story, inv["id"])["totals"]["paid_paise"] == 30000
    ok = _post(reception, f"/api/payments/{p['id']}/reverse", {**body, "approver": ADMIN_APPROVER})
    assert ok.status_code == 200 and ok.json()["status"] == "reversed"


def test_a_admin_reverses_and_allocations_are_released(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "1000", inv["id"]).json()
    assert dues(story) == 0
    res = _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Entered against wrong patient"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "reversed" and body["reversed_reason"] and body["reversed_by"] and len(body["allocations"]) == 1  # original kept
    assert body["unallocated_paise"] == 0
    d = inv_detail(story, inv["id"])
    assert (d["totals"]["paid_paise"], d["totals"]["balance_paise"]) == (0, 100000) and d["payments"][0]["status"] == "reversed"
    assert dues(story) == 100000
    assert_everywhere(story, inv["id"])
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM payment_allocation")) == 1


def test_a_reversal_reason_required_and_twice_refused(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    assert _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "short"}).status_code == 422
    assert _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Entered by mistake today"}).status_code == 200
    again = _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Entered by mistake today"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "PAYMENT_ALREADY_REVERSED"


def test_a_reversing_an_applied_advance_reopens_the_invoice(story: Story) -> None:
    inv = story.issued()
    adv = advance(story, "600").json()
    _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "600"})
    assert dues(story) == 40000
    assert _post(story.client, f"/api/payments/{adv['id']}/reverse", {"reason": "Advance taken in error"}).status_code == 200
    assert dues(story) == 100000 and advance_held(story) == 0
    assert_everywhere(story, inv["id"])


def test_a_reversal_blocked_when_a_refund_exists(story: Story) -> None:
    adv = advance(story, "500").json()
    _post(story.client, "/api/refunds", {"payment_id": adv["id"], "amount_rupees": "100", "reason": "Patient asked for money back", "method_value": "Cash"})
    res = _post(story.client, f"/api/payments/{adv['id']}/reverse", {"reason": "Wrong entry for patient"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "PAYMENT_HAS_REFUND"


def test_a_reversal_is_audited_with_balances(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "250", inv["id"]).json()
    _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Bounced cheque from bank"})
    e = _audit(story.engine, "payment.reverse", p["id"])[0]
    assert e.before_json["invoice_balances"][str(inv["id"])] == 75000 and e.after_json["invoice_balances"][str(inv["id"])] == 100000
    assert e.reason == "Bounced cheque from bank" and e.after_json["approved_by_staff_id"]


def test_a_finance_manager_can_reverse_directly(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    finance = story.role_client("Finance Manager", "fin_rev")
    assert _post(finance, f"/api/payments/{p['id']}/reverse", {"reason": "Duplicate entry found today"}).status_code == 200


# --------------------------------------------------------------------------- B. receipts


def test_b_receipt_content_and_sequence(story: Story) -> None:
    inv = story.issued()
    p1 = pay(story, "100", inv["id"], method="UPI", reference="UTR9").json()
    p2 = pay(story, "100", inv["id"]).json()
    assert p1["receipt_number"] != p2["receipt_number"] and p1["receipt_number"].startswith("RC-") and inv["code"].startswith("INV-")
    r = story.client.get(f"/api/payments/{p1['id']}/receipt").json()
    assert r["document"] == "receipt" and r["amount_paise"] == 10000 and r["reference"] == "UTR9"
    assert r["patient"]["full_name"] == "Anil Kumar" and r["allocations"][0]["invoice_code"] == inv["code"]
    assert r["cancelled"] is False and r["centre"]["name"] and r["received_by"]


def test_b_first_print_is_original_then_duplicate(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    assert story.client.get(f"/api/payments/{p['id']}/receipt").json()["is_duplicate"] is False
    assert story.client.get(f"/api/payments/{p['id']}/receipt").json()["print_count"] == 0  # viewing never counts
    first = _post(story.client, f"/api/payments/{p['id']}/receipt/print").json()
    assert first["print_count"] == 1 and first["is_duplicate"] is True  # the next copy is a duplicate
    _post(story.client, f"/api/payments/{p['id']}/receipt/print")
    assert [a.action for a in _audit(story.engine, "receipt.print")] and len(_audit(story.engine, "receipt.reprint")) == 1
    assert story.client.get(f"/api/payments/{p['id']}/receipt").json()["print_count"] == 2


def test_b_reversed_payment_receipt_is_cancelled(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Wrong amount keyed in"})
    r = story.client.get(f"/api/payments/{p['id']}/receipt").json()
    assert r["cancelled"] is True and r["status"] == "reversed"


def test_b_receipt_unknown_payment_is_404(story: Story) -> None:
    assert story.client.get("/api/payments/99999/receipt").status_code == 404
    assert _post(story.client, "/api/payments/99999/receipt/print").status_code == 404


# --------------------------------------------------------------------------- C. refunds


def _refund_req(story: Story, payment_id: int, amount: str, client: TestClient | None = None, **kw):
    body = {"payment_id": payment_id, "amount_rupees": amount, "reason": "Patient asked for money back", "method_value": "Cash", **kw}
    return _post(client or story.client, "/api/refunds", body)


def _decide(client: TestClient, rid: int, decision: str = "approve", **kw):
    return _post(client, f"/api/refunds/{rid}/decision", {"decision": decision, **kw})


def _process(client: TestClient, rid: int, **kw):
    return _post(client, f"/api/refunds/{rid}/process", {"method_value": "Cash", **kw})


def test_c_advance_refund_full_flow(story: Story) -> None:
    adv = advance(story, "800").json()
    req = _refund_req(story, adv["id"], "300")
    assert req.status_code == 201 and req.json()["status"] == "requested" and req.json()["code"].startswith("RQ-")
    assert advance_held(story) == 80000  # nothing moves until processed
    assert _decide(story.client, req.json()["id"]).json()["status"] == "approved"
    done = _process(story.client, req.json()["id"])
    assert done.status_code == 200 and done.json()["status"] == "processed" and done.json()["refund_code"].startswith("RF-")
    assert advance_held(story) == 50000
    with Session(story.engine) as s:
        refund = s.scalar(select(Refund))
        assert refund.payment_id == adv["id"] and refund.amount_paise == 30000 and refund.approved_by_staff_id
    assert_everywhere(story)


def test_c_refund_never_above_refundable(story: Story) -> None:
    adv = advance(story, "500").json()
    over = _refund_req(story, adv["id"], "500.01")
    assert over.status_code == 409 and over.json()["error"]["code"] == "REFUND_EXCEEDS_REFUNDABLE"
    assert _refund_req(story, adv["id"], "300").status_code == 201
    again = _refund_req(story, adv["id"], "200.01")  # 300 is reserved by the pending request
    assert again.status_code == 409 and again.json()["error"]["refundable_paise"] == 20000
    assert _refund_req(story, adv["id"], "200").status_code == 201


def test_c_allocated_payment_has_nothing_refundable(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "500", inv["id"]).json()
    assert _refund_req(story, p["id"], "1").status_code == 409


def test_c_reversed_payment_cannot_be_refunded(story: Story) -> None:
    adv = advance(story, "500").json()
    _post(story.client, f"/api/payments/{adv['id']}/reverse", {"reason": "Entered by mistake today"})
    assert _refund_req(story, adv["id"], "10").status_code == 409


def test_c_refund_needs_an_approver(story: Story) -> None:
    adv = advance(story, "500").json()
    reception = story.role_client("Reception", "rec_refund")
    rid = _refund_req(story, adv["id"], "100", client=reception).json()["id"]
    need = _decide(reception, rid)
    assert need.status_code == 409 and need.json()["error"]["code"] == "REFUND_APPROVAL_REQUIRED"
    assert _decide(reception, rid, approver={"username": "admin", "password": "bad"}).status_code == 403
    ok = _decide(reception, rid, approver=ADMIN_APPROVER)
    assert ok.status_code == 200 and ok.json()["decided_by"]
    finance = story.role_client("Finance Manager", "fin_refund")
    rid2 = _refund_req(story, adv["id"], "50").json()["id"]
    assert _decide(finance, rid2).status_code == 200  # approve.refund held directly


def test_c_reject_flow(story: Story) -> None:
    adv = advance(story, "500").json()
    rid = _refund_req(story, adv["id"], "100").json()["id"]
    assert _decide(story.client, rid, "reject").status_code == 422  # reason needed
    res = _decide(story.client, rid, "reject", reject_reason="Not eligible under policy")
    assert res.json()["status"] == "rejected" and res.json()["reject_reason"]
    assert _process(story.client, rid).status_code == 409
    assert _decide(story.client, rid).status_code == 409
    assert _refund_req(story, adv["id"], "500").status_code == 201  # the rejected amount is free again


def test_c_process_rules(story: Story) -> None:
    adv = advance(story, "500").json()
    rid = _refund_req(story, adv["id"], "100", method_value="UPI").json()["id"]
    assert _process(story.client, rid).status_code == 409  # not approved yet
    _decide(story.client, rid)
    assert _process(story.client, rid, method_value="UPI").status_code == 422  # reference needed
    assert _process(story.client, rid, method_value="Barter").status_code == 422
    ok = _process(story.client, rid, method_value="UPI", reference="UTR-REF-1")
    assert ok.status_code == 200 and ok.json()["process_reference"] == "UTR-REF-1" and ok.json()["method_value"] == "UPI"
    assert _process(story.client, rid).status_code == 409  # only once


def test_c_setting_can_skip_approval(story: Story) -> None:
    _set_setting(story.engine, "refund_requires_approval", False)
    adv = advance(story, "500").json()
    res = _refund_req(story, adv["id"], "100")
    assert res.json()["status"] == "approved"
    assert _process(story.client, res.json()["id"]).status_code == 200


def test_c_refund_policy_none_and_partial(story: Story) -> None:
    adv = advance(story, "1000").json()
    _set_setting(story.engine, "refund_policy", {"mode": "partial", "partial_percent": 50})
    assert _refund_req(story, adv["id"], "500.01").status_code == 409
    assert _refund_req(story, adv["id"], "500").status_code == 201
    _set_setting(story.engine, "refund_policy", {"mode": "none", "partial_percent": 0})
    res = _refund_req(story, adv["id"], "1")
    assert res.status_code == 409 and res.json()["error"]["code"] == "REFUND_NOT_ALLOWED"


def test_c_credit_note_refund_on_overpaid_invoice(story: Story) -> None:
    inv = story.issued()
    pay(story, "1000", inv["id"])
    cn = _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("300")).json()
    d = inv_detail(story, inv["id"])
    assert d["totals"]["balance_paise"] == -30000
    note_id = d["credit_notes"][0]["id"]
    assert cn["credit_notes"][0]["amount_paise"] == 30000
    over = _post(story.client, "/api/refunds", {"credit_note_id": note_id, "amount_rupees": "300.01", "reason": "Service cancelled by patient", "method_value": "Cash"})
    assert over.status_code == 409
    req = _post(story.client, "/api/refunds", {"credit_note_id": note_id, "amount_rupees": "300", "reason": "Service cancelled by patient", "method_value": "Cash"})
    assert req.status_code == 201 and req.json()["source_type"] == "credit_note"
    _decide(story.client, req.json()["id"])
    assert _process(story.client, req.json()["id"]).status_code == 200
    d2 = inv_detail(story, inv["id"])
    assert d2["totals"]["balance_paise"] == 0 and d2["totals"]["paid_paise"] == 70000
    assert dues(story) == 0 and statement(story)["closing_paise"] == 0
    assert_everywhere(story, inv["id"])


def test_c_credit_note_refund_needs_overpayment(story: Story) -> None:
    inv = story.issued()
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("300"))
    note_id = inv_detail(story, inv["id"])["credit_notes"][0]["id"]
    res = _post(story.client, "/api/refunds", {"credit_note_id": note_id, "amount_rupees": "1", "reason": "Service cancelled by patient", "method_value": "Cash"})
    assert res.status_code == 409  # nothing was paid, so nothing to give back


def test_c_refund_request_validation(story: Story) -> None:
    adv = advance(story, "500").json()
    base = {"amount_rupees": "10", "reason": "Patient asked for money back", "method_value": "Cash"}
    assert _post(story.client, "/api/refunds", {**base}).status_code == 422  # no source
    assert _post(story.client, "/api/refunds", {**base, "payment_id": adv["id"], "credit_note_id": 1}).status_code == 422
    assert _post(story.client, "/api/refunds", {**base, "payment_id": adv["id"], "reason": "short"}).status_code == 422
    assert _post(story.client, "/api/refunds", {**base, "payment_id": adv["id"], "method_value": "Barter"}).status_code == 422
    assert _post(story.client, "/api/refunds", {**base, "payment_id": 99999}).status_code == 404


def test_c_refund_list_options_and_audit(story: Story) -> None:
    adv = advance(story, "500").json()
    rid = _refund_req(story, adv["id"], "100").json()["id"]
    opts = story.client.get(f"/api/billing/patients/{story.patient['id']}/refund-options").json()
    assert opts["payments"][0]["refundable_paise"] == 40000  # 500 minus the 100 reserved
    assert story.client.get("/api/refunds?status=requested").json()["total"] == 1
    assert story.client.get("/api/refunds?status=processed").json()["total"] == 0
    _decide(story.client, rid)
    _process(story.client, rid)
    for action in ("refund.request", "refund.approve", "refund.process"):
        assert _audit(story.engine, action, rid), action


def test_c_refund_receipt_prints_and_marks_duplicates(story: Story) -> None:
    adv = advance(story, "500").json()
    rid = _refund_req(story, adv["id"], "100").json()["id"]
    assert story.client.get(f"/api/refunds/{rid}/receipt").status_code == 409  # not processed yet
    _decide(story.client, rid)
    _process(story.client, rid)
    r = story.client.get(f"/api/refunds/{rid}/receipt").json()
    assert r["document"] == "refund_receipt" and r["amount_paise"] == 10000 and r["is_duplicate"] is False
    assert _post(story.client, f"/api/refunds/{rid}/receipt/print").json()["is_duplicate"] is True


# --------------------------------------------------------------------------- D. waivers


def _waive(client: TestClient, invoice_id: int, amount: str, **kw):
    return _post(client, f"/api/invoices/{invoice_id}/waivers", {"amount_rupees": amount, "reason_value": "Management concession", **kw})


def test_d_waiver_lowers_balance_and_is_recorded(story: Story) -> None:
    inv = story.issued()
    res = _waive(story.client, inv["id"], "250")
    assert res.status_code == 201, res.text
    d = res.json()
    assert (d["totals"]["waived_paise"], d["totals"]["balance_paise"], d["totals"]["total_paise"]) == (25000, 75000, 100000)
    assert d["waivers"][0]["code"].startswith("WV-") and d["waivers"][0]["approved_by"] and d["waivers"][0]["reason_value"] == "Management concession"
    assert dues(story) == 75000
    with Session(story.engine) as s:
        assert s.scalar(select(InvoiceWaiver.amount_paise)) == 25000
    assert_everywhere(story, inv["id"])


def test_d_waived_discounted_and_credited_are_different_measures(story: Story) -> None:
    inv = story.create([story.item(discount={"type": "percent", "percent": "10", "reason_value": "Promotional"})]).json()
    _post(story.client, f"/api/invoices/{inv['id']}/issue", {})
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("100"))
    _waive(story.client, inv["id"], "200")
    t = inv_detail(story, inv["id"])["totals"]
    assert (t["discount_paise"], t["credit_paise"], t["waived_paise"]) == (10000, 10000, 20000)
    assert t["total_paise"] == 90000 and t["balance_paise"] == 60000
    a = acct(story)
    assert a["waived_paise"] == 20000 and a["credit_notes"][0]["amount_paise"] == 10000


def test_d_waiver_limits_and_reason(story: Story) -> None:
    inv = story.issued()
    assert _waive(story.client, inv["id"], "1000.01").status_code == 422
    assert _waive(story.client, inv["id"], "10", reason_value="Because").status_code == 422
    assert _waive(story.client, inv["id"], "0").status_code == 422
    pay(story, "900", inv["id"])
    assert _waive(story.client, inv["id"], "100.01").status_code == 422
    assert _waive(story.client, inv["id"], "100").status_code == 201
    assert inv_detail(story, inv["id"])["totals"]["balance_paise"] == 0


def test_d_waiver_needs_an_approver_for_reception(story: Story) -> None:
    inv = story.issued()
    reception = story.role_client("Reception", "rec_waive")
    res = _waive(reception, inv["id"], "100")
    assert res.status_code == 409 and res.json()["error"]["code"] == "WAIVER_APPROVAL_REQUIRED"
    assert _waive(reception, inv["id"], "100", approver={"username": "admin", "password": "nope"}).status_code == 403
    assert _waive(reception, inv["id"], "100", approver=ADMIN_APPROVER).status_code == 201


def test_d_waiver_only_on_issued_invoice_and_audited(story: Story) -> None:
    draft = story.draft()
    assert _waive(story.client, draft["id"], "10").status_code == 409
    _post(story.client, f"/api/invoices/{draft['id']}/issue", {})
    w = _waive(story.client, draft["id"], "10", note="Hardship case").json()
    assert w["waivers"][0]["note"] == "Hardship case"
    e = _audit(story.engine, "invoice.waive")[0]
    assert e.before_json["balance_paise"] == 100000 and e.after_json["balance_paise"] == 99000 and e.after_json["approved_by_staff_id"]


def test_d_fully_waived_invoice_shows_paid_status_and_zero_dues(story: Story) -> None:
    inv = story.issued()
    d = _waive(story.client, inv["id"], "1000").json()
    assert d["totals"]["balance_paise"] == 0 and d["payment_status"] == "paid"
    assert dues(story) == 0 and acct(story)["waived_paise"] == 100000


# --------------------------------------------------------------------------- E. registration fee


def _fee(story: Story, body: dict, client: TestClient | None = None):
    return _post(client or story.client, f"/api/billing/patients/{story.patient['id']}/registration-fee", body)


def _fee_status(story: Story) -> str:
    return story.client.get(f"/api/billing/patients/{story.patient['id']}/account").json()["registration_fee_status"]


@pytest.fixture()
def fee_story(story: Story) -> Story:
    _make_service(story.client, "Registration fee", "registration", "200", pricing="one_time")
    return story


def test_e_collect_creates_invoice_line_and_payment_together(fee_story: Story) -> None:
    res = _fee(fee_story, {"action": "collect", "payment": {"method_value": "Cash"}})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "paid" and body["receipt_number"].startswith("RC-")
    d = inv_detail(fee_story, body["invoice_id"])
    assert d["status"] == "issued" and d["lines"][0]["source_type"] == "registration" and d["totals"]["balance_paise"] == 0
    assert _fee_status(fee_story) == "paid" and dues(fee_story) == 0
    assert_everywhere(fee_story, body["invoice_id"])


def test_e_bill_to_account_only_adds_the_line(fee_story: Story) -> None:
    res = _fee(fee_story, {"action": "bill"})
    assert res.status_code == 200 and res.json()["status"] == "due"
    assert inv_detail(fee_story, res.json()["invoice_id"])["status"] == "draft"
    with Session(fee_story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM payment")) == 0


def test_e_waive_needs_approver_and_reason(fee_story: Story) -> None:
    reception = fee_story.role_client("Reception", "rec_fee")
    body = {"action": "waive", "waiver": {"reason_value": "Management concession"}}
    need = _fee(fee_story, body, reception)
    assert need.status_code == 409 and need.json()["error"]["code"] == "WAIVER_APPROVAL_REQUIRED"
    assert _fee(fee_story, {"action": "waive"}).status_code == 422
    ok = _fee(fee_story, {"action": "waive", "waiver": {**body["waiver"], "approver": ADMIN_APPROVER}}, reception)
    assert ok.status_code == 200 and ok.json()["status"] == "waived"
    assert _fee_status(fee_story) == "waived" and dues(fee_story) == 0


def test_e_only_one_registration_fee_per_patient(fee_story: Story) -> None:
    assert _fee(fee_story, {"action": "collect", "payment": {"method_value": "Cash"}}).status_code == 200
    for body in ({"action": "collect", "payment": {"method_value": "Cash"}}, {"action": "bill"}, {"action": "waive", "waiver": {"reason_value": "Other"}}):
        res = _fee(fee_story, body)
        assert res.status_code == 409 and res.json()["error"]["code"] == "REGISTRATION_FEE_SETTLED"
    assert _fee(fee_story, {"action": "bill"}).status_code == 409
    with Session(fee_story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice_line WHERE source_type = 'registration'")) == 1


def test_e_billed_fee_cannot_be_billed_again(fee_story: Story) -> None:
    _fee(fee_story, {"action": "bill"})
    res = _fee(fee_story, {"action": "bill"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "REGISTRATION_FEE_ALREADY_BILLED"
    on_draft = _fee(fee_story, {"action": "collect", "payment": {"method_value": "Cash"}})
    assert on_draft.status_code == 409 and on_draft.json()["error"]["code"] == "REGISTRATION_FEE_ON_DRAFT"


def test_e_collect_after_issued_due_invoice(fee_story: Story) -> None:
    inv_id = _fee(fee_story, {"action": "bill"}).json()["invoice_id"]
    _post(fee_story.client, f"/api/invoices/{inv_id}/issue", {})
    assert _fee_status(fee_story) == "due"
    res = _fee(fee_story, {"action": "collect", "payment": {"method_value": "UPI", "reference": "UPI-77"}})
    assert res.status_code == 200 and res.json()["status"] == "paid"


def test_e_waive_after_issued_due_invoice(fee_story: Story) -> None:
    inv_id = _fee(fee_story, {"action": "bill"}).json()["invoice_id"]
    _post(fee_story.client, f"/api/invoices/{inv_id}/issue", {})
    res = _fee(fee_story, {"action": "waive", "waiver": {"reason_value": "Staff concession"}})
    assert res.status_code == 200 and res.json()["status"] == "waived"


def test_e_no_registration_service_gives_clear_error(story: Story) -> None:
    res = _fee(story, {"action": "bill"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "ITEM_NOT_BILLABLE"


def test_e_failed_collect_leaves_nothing_behind(fee_story: Story) -> None:
    res = _fee(fee_story, {"action": "collect", "payment": {"method_value": "UPI"}})  # reference missing
    assert res.status_code == 422
    with Session(fee_story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice")) == 0 and s.scalar(text("SELECT COUNT(*) FROM payment")) == 0
    assert _fee_status(fee_story) == "not_charged"


def _second_patient(story: Story) -> dict:
    from tests.factories import create_patient_api

    return create_patient_api(story.client, full_name="Second Patient", phone="9876511111", aadhaar="3456 7890 1234")


def _book_assessment(story: Story, patient_id: int, start: str):
    return _post(
        story.client,
        "/api/appointments",
        {"patient_id": patient_id, "kind": "assessment", "staff_id": story.doctor["id"], "date": MON.isoformat(), "start_time": start},
    )


def test_e_registration_fee_blocks_booking_only_when_setting_on_and_due(fee_story: Story) -> None:
    p2 = _second_patient(fee_story)
    assert _post(fee_story.client, f"/api/billing/patients/{p2['id']}/registration-fee", {"action": "bill"}).status_code == 200
    _set_setting(fee_story.engine, "registration_fee_blocks_booking", True)
    blocked = _book_assessment(fee_story, p2["id"], "12:00")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "REGISTRATION_FEE_DUE"
    _set_setting(fee_story.engine, "registration_fee_blocks_booking", False)
    assert _book_assessment(fee_story, p2["id"], "12:00").status_code == 201  # setting off by default


def test_e_booking_allowed_when_fee_not_charged_or_paid_even_with_setting_on(fee_story: Story) -> None:
    _set_setting(fee_story.engine, "registration_fee_blocks_booking", True)
    p2 = _second_patient(fee_story)
    assert _book_assessment(fee_story, p2["id"], "13:00").status_code == 201  # not charged yet
    p3 = _post(
        fee_story.client, "/api/patients",
        {"full_name": "Third Patient", "date_of_birth": "1990-05-14", "sex": "female", "phone": "9876522222", "address_line": "1 Road",
         "city": "Bengaluru", "pincode": "560025", "id_type_value": "Aadhaar", "id_number": "4567 8901 2345"},
    ).json()
    assert _post(fee_story.client, f"/api/billing/patients/{p3['id']}/registration-fee", {"action": "collect", "payment": {"method_value": "Cash"}}).status_code == 200
    assert _book_assessment(fee_story, p3["id"], "14:00").status_code == 201


# --------------------------------------------------------------------------- F. manual lines


def _manual(client: TestClient, invoice_id: int, **kw):
    body = {"description": "Bandage supply", "qty": 2, "rate_rupees": "150", "reason": "Supplies used in clinic", **kw}
    return _post(client, f"/api/invoices/{invoice_id}/lines", body)


def test_f_manual_line_on_draft_updates_totals_and_is_audited(story: Story) -> None:
    draft = story.draft()
    res = _manual(story.client, draft["id"], tax_percent="5")
    assert res.status_code == 201, res.text
    d = res.json()
    line = d["lines"][-1]
    assert (line["source_type"], line["qty"], line["unit_price_paise"], line["tax_paise"], line["line_total_paise"]) == ("manual", 2, 15000, 1500, 31500)
    assert d["totals"]["total_paise"] == 100000 + 31500
    entry = [e for e in _audit(story.engine, "invoice_line.add") if e.reason == "Supplies used in clinic"]
    assert entry and entry[0].after_json["source_type"] == "manual"


def test_f_manual_line_never_on_issued_or_void(story: Story) -> None:
    void = story.draft()
    _post(story.client, f"/api/invoices/{void['id']}/void", {"reason": "Created by mistake today"})
    inv = story.issued()
    res = _manual(story.client, inv["id"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "INVOICE_NOT_DRAFT"
    assert _manual(story.client, void["id"]).status_code == 409


def test_f_manual_line_needs_its_own_permission(story: Story) -> None:
    draft = story.draft()
    assert _manual(story.role_client("Reception", "rec_manual"), draft["id"]).status_code == 403
    finance = story.role_client("Finance Manager", "fin_manual")
    assert _manual(finance, draft["id"]).status_code == 201


def test_f_manual_line_validation(story: Story) -> None:
    draft = story.draft()
    assert _manual(story.client, draft["id"], qty=0).status_code == 422
    assert _manual(story.client, draft["id"], rate_rupees="0").status_code == 422
    assert _manual(story.client, draft["id"], reason="x").status_code == 422
    assert _manual(story.client, draft["id"], department_id=99999).status_code == 422
    assert _manual(story.client, draft["id"], tax_percent="abc").status_code == 422
    dept = story.client.get("/api/billing/options").json()["departments"][0]["id"]
    ok = _manual(story.client, draft["id"], department_id=dept)
    assert ok.status_code == 201 and ok.json()["lines"][-1]["department_name"]


def test_f_manual_line_then_issue_and_pay(story: Story) -> None:
    draft = story.draft()
    _manual(story.client, draft["id"])
    issued = _post(story.client, f"/api/invoices/{draft['id']}/issue", {}).json()
    assert issued["totals"]["total_paise"] == 130000
    assert pay(story, "1300", draft["id"]).status_code == 201
    assert_everywhere(story, draft["id"])


def test_f_two_manual_lines_can_share_a_description(story: Story) -> None:
    draft = story.draft()
    assert _manual(story.client, draft["id"]).status_code == 201
    assert _manual(story.client, draft["id"]).status_code == 201
    assert len(inv_detail(story, draft["id"])["lines"]) == 3


# --------------------------------------------------------------------------- G. approver lockout


def test_g_five_wrong_passwords_lock_the_approver_flow(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    reception = story.role_client("Reception", "rec_lock")
    codes = [r.json()["error"]["code"] for r in fail_approver(reception, story, 5)]
    assert codes[:4] == ["APPROVER_INVALID"] * 4 and codes[4] == "APPROVER_LOCKED"
    locked = _post(reception, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Now with the right password", "approver": ADMIN_APPROVER})
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "APPROVER_LOCKED"
    assert "minute" in locked.json()["error"]["message"]
    assert len(_audit(story.engine, "approver.check_failed")) == 5 and len(_audit(story.engine, "approver.locked")) >= 1


def test_g_lock_ends_after_ten_minutes(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    reception = story.role_client("Reception", "rec_unlock")
    fail_approver(reception, story, 5)
    later = datetime(2026, 6, 8, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))).astimezone(timezone.utc) + timedelta(minutes=11)
    freeze_utc(monkeypatch, later)
    ok = _post(reception, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Lock window has passed now", "approver": ADMIN_APPROVER})
    assert ok.status_code == 200


def test_g_four_failures_do_not_lock(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    reception = story.role_client("Reception", "rec_four")
    fail_approver(reception, story, 4)
    ok = _post(reception, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Right password on fifth try", "approver": ADMIN_APPROVER})
    assert ok.status_code == 200


def test_g_failures_against_one_approver_lock_it_for_everyone(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    a = story.role_client("Reception", "rec_a")
    b = story.role_client("Reception", "rec_b")
    fail_approver(a, story, 3)
    fail_approver(b, story, 2)
    res = _post(b, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Another user same approver", "approver": ADMIN_APPROVER})
    assert res.status_code == 429


def test_g_failures_for_other_approvers_do_not_lock_this_one(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    reception = story.role_client("Reception", "rec_other")
    fail_approver(reception, story, 3, username="ghost1")
    fail_approver(reception, story, 1, username="ghost2")
    ok = _post(reception, f"/api/payments/{_first_payment_id(story)}/reverse", {"reason": "Different approver names used", "approver": ADMIN_APPROVER})
    assert ok.status_code == 200


def test_g_self_approval_is_never_locked(story: Story) -> None:
    inv = story.issued()
    p = pay(story, "100", inv["id"]).json()
    other = story.role_client("Reception", "rec_burn")
    fail_approver(other, story, 6, username="admin")
    assert _post(story.client, f"/api/payments/{p['id']}/reverse", {"reason": "Admin holds the approval itself"}).status_code == 200


def test_g_lockout_applies_to_discounts_credit_notes_and_waivers_too(story: Story) -> None:
    inv = story.issued()
    reception = story.role_client("Reception", "rec_all")
    bad = {"username": "admin", "password": "wrong"}
    for _ in range(5):
        _post(reception, f"/api/invoices/{inv['id']}/credit-notes", _cn("10", approver=bad))
    res = _waive(reception, inv["id"], "10", approver=ADMIN_APPROVER)
    assert res.status_code == 429
    disc = story.create([story.item(discount={"type": "percent", "percent": "10", "reason_value": "Promotional"})], approver=ADMIN_APPROVER, client=reception)
    assert disc.status_code in (409, 429)


# --------------------------------------------------------------------------- H. account and statement


def test_h_account_detail_lists_everything_from_the_views(story: Story) -> None:
    inv = story.issued()
    pay(story, "300", inv["id"])
    adv = advance(story, "400").json()
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("100"))
    _waive(story.client, inv["id"], "50")
    _refund_req(story, adv["id"], "100")
    a = acct(story)
    assert len(a["invoices"]) == 1 and len(a["payments"]) == 2 and len(a["credit_notes"]) == 1 and len(a["waivers"]) == 1 and len(a["refunds"]) == 1
    assert a["invoices"][0]["balance_paise"] == 55000 and a["dues_paise"] == 55000 and a["advance_held_paise"] == 40000
    assert a["net_paise"] == 15000 and a["payments"][0]["unallocated_paise"] == 40000


def test_h_get_patient_account_includes_payments_advance_and_refunds(story: Story) -> None:
    inv = story.issued()
    pay(story, "600", inv["id"])
    adv = advance(story, "500").json()
    rid = _refund_req(story, adv["id"], "200").json()["id"]
    _decide(story.client, rid)
    _process(story.client, rid)
    with Session(story.engine) as s:
        account = billing_interface.get_patient_account(s, story.patient["id"])
    assert (account.billed_paise, account.paid_paise, account.advance_held_paise, account.refunded_paise, account.dues_paise) == (100000, 60000, 30000, 20000, 40000)


def test_h_statement_rows_and_closing_balance(story: Story) -> None:
    inv = story.issued()
    pay(story, "400", inv["id"])
    st = statement(story)
    assert st["opening_paise"] == 0
    assert [r["type"] for r in st["rows"]] == ["invoice", "payment"]
    assert [r["balance_paise"] for r in st["rows"]] == [100000, 60000]
    assert (st["rows"][0]["debit_paise"], st["rows"][1]["credit_paise"]) == (100000, 40000)
    assert st["closing_paise"] == 60000 == dues(story)
    assert st["total_debit_paise"] == 100000 and st["total_credit_paise"] == 40000


def test_h_statement_reconciles_after_a_busy_history(story: Story) -> None:
    inv = story.issued()
    other = extra_invoice(story, 30000)
    p1 = pay(story, "200", inv["id"]).json()
    adv = advance(story, "900").json()
    _post(story.client, f"/api/invoices/{inv['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "300"})
    _post(story.client, f"/api/invoices/{other['id']}/credit-notes", _cn("50"))
    _waive(story.client, inv["id"], "100")
    _post(story.client, f"/api/payments/{p1['id']}/reverse", {"reason": "Cheque dishonoured by bank"})
    rid = _refund_req(story, adv["id"], "200").json()["id"]
    _decide(story.client, rid)
    _process(story.client, rid)
    assert_everywhere(story)
    st = statement(story)
    kinds = {r["type"] for r in st["rows"]}
    assert {"invoice", "payment", "payment_reversed", "credit_note", "waiver", "refund", "advance_applied"} <= kinds
    assert st["closing_paise"] == dues(story) - advance_held(story)


def test_h_statement_opening_balance_for_a_later_range(story: Story) -> None:
    inv = story.issued()
    pay(story, "300", inv["id"], business_date="2026-06-03")
    later = statement(story, "2026-06-04", "2026-06-30")
    assert later["opening_paise"] == -30000
    full = statement(story)
    inside = statement(story, "2026-06-08", "2026-06-08")
    assert inside["opening_paise"] == statement(story, "2026-01-01", "2026-06-07")["closing_paise"]
    assert full["closing_paise"] == inside["closing_paise"]
    empty = statement(story, "2025-01-01", "2025-12-31")
    assert empty["rows"] == [] and empty["opening_paise"] == 0 == empty["closing_paise"]


def test_h_statement_range_validation(story: Story) -> None:
    pid = story.patient["id"]
    assert story.client.get(f"/api/billing/patients/{pid}/statement?date_from=2026-06-10&date_to=2026-06-01").status_code == 422
    assert story.client.get(f"/api/billing/patients/{pid}/statement?date_from=2010-01-01&date_to=2026-06-01").status_code == 422
    assert story.client.get(f"/api/billing/patients/{pid}/statement?date_from=bad&date_to=2026-06-01").status_code == 422
    assert story.client.get("/api/billing/patients/99999/statement?date_from=2026-01-01&date_to=2026-06-01").status_code == 404


def test_h_csv_matches_the_screen_data_and_is_audited(story: Story) -> None:
    inv = story.issued()
    pay(story, "400", inv["id"])
    pid = story.patient["id"]
    res = story.client.get(f"/api/billing/patients/{pid}/statement?date_from=2026-01-01&date_to=2026-12-31&format=csv")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv") and "attachment" in res.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(res.text)))
    st = statement(story)
    header_at = next(i for i, r in enumerate(rows) if r and r[0] == "Date")
    body = rows[header_at + 1 : -1]
    assert len(body) == len(st["rows"])
    for csv_row, row in zip(body, st["rows"]):
        assert csv_row[0] == row["date"] and csv_row[2] == row["reference"] and csv_row[6] == f"{row['balance_paise'] // 100}.{row['balance_paise'] % 100:02d}"
    assert rows[-1][1] == f"{st['closing_paise'] // 100}.{st['closing_paise'] % 100:02d}"
    assert _audit(story.engine, "statement.export")


def test_h_csv_neutralises_formula_cells() -> None:
    from app.services.account_service import statement_csv

    data = {
        "patient": {"full_name": "=cmd|' /C calc'!A0", "code": "PT-1"}, "date_from": "2026-01-01", "date_to": "2026-01-31", "opening_paise": 0,
        "rows": [{"date": "2026-01-02", "type_label": "Invoice issued", "reference": "+SUM(1)", "description": "@bad", "debit_paise": 100, "credit_paise": 0, "balance_paise": 100}],
        "closing_paise": 100,
    }
    text_out = statement_csv(data)
    assert "'=cmd" in text_out and "'+SUM" in text_out and "'@bad" in text_out


def test_h_voided_invoice_nets_out_of_the_statement(story: Story) -> None:
    inv = story.issued()
    _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Issued to wrong patient today", "approver": ADMIN_APPROVER})
    st = statement(story)
    assert [r["type"] for r in st["rows"]] == ["invoice", "invoice_void"] and st["closing_paise"] == 0 == dues(story)


def test_h_account_and_statement_permissions(story: Story) -> None:
    story.issued()
    pid = story.patient["id"]
    assert story.role_client("Pharmacist", "pharm_acct").get(f"/api/billing/patients/{pid}/account-detail").status_code == 403
    finance = story.role_client("Finance Manager", "fin_acct")
    assert finance.get(f"/api/billing/patients/{pid}/account-detail").status_code == 200
    assert finance.get(f"/api/billing/patients/{pid}/statement?date_from=2026-01-01&date_to=2026-12-31").status_code == 200


# --------------------------------------------------------------------------- K and database level


def test_k_permission_key_and_role_defaults(api_env) -> None:
    _client, engine, _url = api_env
    with Session(engine) as s:
        assert s.scalar(select(Permission.key).where(Permission.key == "billing.manual_line")) == "billing.manual_line"
        fm = s.scalar(select(Role).where(Role.name == "Finance Manager"))
        rec = s.scalar(select(Role).where(Role.name == "Reception"))
        levels = lambda role: {k: lvl for k, lvl in s.execute(text("SELECT p.key, rp.level FROM role_permission rp JOIN permission p ON p.id = rp.permission_id WHERE rp.role_id = :r"), {"r": role.id}).all()}  # noqa: E731
        assert levels(fm).get("billing.manual_line") == "edit" and "approve.payment_reversal" in levels(fm)
        assert "billing.manual_line" not in levels(rec) and "approve.payment_reversal" not in levels(rec) and levels(rec)["billing.collect"] == "edit"


def test_db_invoice_waiver_and_refund_request_constraints(story: Story) -> None:
    inv = story.issued()
    with Session(story.engine) as s:
        branch_id = s.scalar(text("SELECT branch_id FROM invoice WHERE id = :i"), {"i": inv["id"]})
        base = dict(code="WV-X", branch_id=branch_id, invoice_id=inv["id"], patient_id=story.patient["id"], reason_value="Other", approved_by_staff_id=1)
        s.add(InvoiceWaiver(**base, amount_paise=100))
        s.flush()
        for bad in ({"code": "WV-Y", "amount_paise": 0}, {"code": "WV-Z", "amount_paise": 5, "reason_value": "  "}):
            with pytest.raises(IntegrityError):
                with s.begin_nested():
                    s.add(InvoiceWaiver(**{**base, **bad}))
                    s.flush()
        pay_row = Payment(code="RC-T", branch_id=branch_id, patient_id=story.patient["id"], business_date=MON, amount_paise=100, method_value="Cash", kind="advance_deposit", received_by_staff_id=1)
        s.add(pay_row)
        s.flush()
        common = dict(branch_id=branch_id, patient_id=story.patient["id"], amount_paise=10, reason="x" * 10, method_value="Cash", requested_by_staff_id=1)
        s.add(RefundRequest(code="RQ-T1", payment_id=pay_row.id, **common))
        s.flush()
        for bad in (dict(code="RQ-T2"), dict(code="RQ-T3", payment_id=pay_row.id, credit_note_id=1), dict(code="RQ-T4", payment_id=pay_row.id, status="processed"), dict(code="RQ-T5", payment_id=pay_row.id, amount_paise=0), dict(code="RQ-T6", payment_id=pay_row.id, status="paid")):
            with pytest.raises(IntegrityError):
                with s.begin_nested():
                    s.add(RefundRequest(**{**common, **bad}))
                    s.flush()
        s.rollback()


def test_db_invoice_balance_view_columns_and_formula(story: Story) -> None:
    inv = story.issued()
    pay(story, "100", inv["id"])
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("100"))
    _waive(story.client, inv["id"], "100")
    with Session(story.engine) as s:
        row = s.execute(text("SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv["id"]}).one()
    assert tuple(row) == (100000, 10000, 70000, 10000, 10000)


def test_l_migration_0014_cycle_with_data_and_no_drift(tmp_path) -> None:
    import os

    from alembic import command

    from app.db.session import create_db_engine
    from tests.conftest import make_alembic_config

    url = f"sqlite:///{(tmp_path / 'm14.db').as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0013_finance_mis_schema")
        engine = create_db_engine(url)
        try:
            names = {r[0] for r in Session(engine).execute(text("SELECT name FROM sqlite_master WHERE type='table'")).all()}
            assert "invoice_waiver" not in names and "refund_request" not in names
            cols = {r[1] for r in Session(engine).execute(text("PRAGMA table_info(v_invoice_balance)")).all()}
            assert "waived_paise" not in cols and "credit_paise" in cols
        finally:
            engine.dispose()
        command.upgrade(cfg, "head")
        command.check(cfg)
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


# --------------------------------------------------------------------------- I. screens contract


def test_i_b2_screens_are_discovered(story: Story) -> None:
    screens = {s["id"]: s for s in story.client.get("/api/ui/screens").json()["screens"]}
    assert {"BillingAccount", "BillingStatementPrint", "BillingReceipt", "BillingRefundReceipt"} <= set(screens)
    assert screens["BillingAccount"]["route"] == "#/billing/patient/:id"
    assert screens["BillingStatementPrint"]["route"] == "#/billing/patient/:id/statement"
    assert screens["BillingReceipt"]["route"] == "#/billing/receipt/:id"
    assert screens["BillingRefundReceipt"]["route"] == "#/billing/refund/:id/receipt"


def test_i_unauthenticated_and_csrf_on_collections(api_env) -> None:
    client, _e, _u = api_env
    assert client.get("/api/payments").status_code == 401
    assert client.get("/api/refunds").status_code == 401
    assert api_login(client).status_code == 200
    assert client.post("/api/payments", json={}).status_code in (403, 422)


def test_e_account_returns_registration_fee_price_from_the_service(fee_story: Story) -> None:
    data = fee_story.client.get(f"/api/billing/patients/{fee_story.patient['id']}/account").json()
    assert data["registration_fee_price_paise"] == 20000 and data["registration_fee_status"] == "not_charged"


def test_e_account_registration_fee_price_is_null_without_a_service(story: Story) -> None:
    data = story.client.get(f"/api/billing/patients/{story.patient['id']}/account").json()
    assert data["registration_fee_price_paise"] is None
