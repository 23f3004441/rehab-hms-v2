"""Billing B-4 tests: expenses and payables, day close, dashboard, exports, permissions and audit."""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.factories import CSRF_HEADERS
from tests.test_billing_b1 import ADMIN_APPROVER, MON, Story, _post
from tests.test_billing_b2 import pay


@pytest.fixture()
def story(api_env, monkeypatch):
    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


# --------------------------------------------------------------------------- helpers


def category(client, name: str = "Rent", kind: str = "rent"):
    return _post(client, "/api/expense-categories", {"name": name, "kind": kind})


def first_category(story: Story) -> int:
    res = category(story.client, "Test rent")
    assert res.status_code == 201, res.text
    return res.json()["id"]


def expense_body(cat_id: int, amount: str = "10000", **kw) -> dict:
    body = {"expense_date": MON.isoformat(), "category_id": cat_id, "payee_name": "Sample Landlord", "description": "Monthly rent", "amount_rupees": amount}
    body.update(kw)
    return body


def make_expense(story: Story, amount: str = "10000", approve: bool = True, **kw) -> dict:
    res = _post(story.client, "/api/expenses", expense_body(first_category_cached(story), amount, **kw))
    assert res.status_code == 201, res.text
    exp = res.json()
    if approve:
        ok = _post(story.client, f"/api/expenses/{exp['id']}/approve", {})
        assert ok.status_code == 200, ok.text
        exp = ok.json()
    return exp


def first_category_cached(story: Story) -> int:
    if not hasattr(story, "b4_category"):
        story.b4_category = first_category(story)
    return story.b4_category


def pay_exp(client, expense_id: int, amount: str, method: str = "Cash", **kw):
    body = {"amount_rupees": amount, "method_value": method, **kw}
    return _post(client, f"/api/expenses/{expense_id}/payments", body)


def view_row(story: Story, expense_id: int) -> tuple[int, int, int]:
    with Session(story.engine) as s:
        r = s.execute(text("SELECT total_paise, paid_paise, outstanding_paise FROM v_expense_balance WHERE expense_id = :i"), {"i": expense_id}).one()
    return int(r[0]), int(r[1]), int(r[2])


def audit_actions(story: Story) -> list[str]:
    with Session(story.engine) as s:
        return [r[0] for r in s.execute(text("SELECT action FROM audit_log ORDER BY id")).all()]


def clerk(story: Story, username: str = "clerk1"):
    """A user who can enter expenses but holds no approval key."""
    role = _post(story.client, "/api/roles", {"name": "Expense Clerk"}).json()
    grants = {"grants": [{"permission_key": "billing.expenses", "level": "edit"}]}
    assert story.client.put(f"/api/roles/{role['id']}/permissions", json=grants, headers=CSRF_HEADERS).status_code == 200
    return story.role_client("Expense Clerk", username)


def close_body(story: Story, counted: dict, bdate: date | None = None, **kw) -> dict:
    return {"business_date": (bdate or MON).isoformat(), "counted": counted, **kw}


def cash_counted(preview: dict) -> dict:
    return {m["mode"]: f"{m['expected_paise'] // 100}.{m['expected_paise'] % 100:02d}" for m in preview["modes"]}


def preview(story: Story, bdate: date | None = None, client=None, opening: str | None = None) -> dict:
    extra = f"&opening_cash_rupees={opening}" if opening else ""
    res = (client or story.client).get(f"/api/day-close/preview?business_date={(bdate or MON).isoformat()}{extra}")
    assert res.status_code == 200, res.text
    return res.json()


# --------------------------------------------------------------------------- A. categories and expenses


def test_a_categories_list_add_deactivate(story: Story) -> None:
    c = category(story.client, "Cleaning supplies", "consumables")
    assert c.status_code == 201 and c.json()["is_active"] is True
    assert category(story.client, "cleaning SUPPLIES", "consumables").status_code == 422  # same name, any case
    assert any(x["name"] == "Cleaning supplies" for x in story.client.get("/api/expense-categories").json())
    off = _post(story.client, f"/api/expense-categories/{c.json()['id']}/deactivate")
    assert off.json()["is_active"] is False
    assert all(x["name"] != "Cleaning supplies" for x in story.client.get("/api/expense-categories?include_inactive=false").json())
    again = _post(story.client, "/api/expenses", expense_body(c.json()["id"]))
    assert again.status_code == 422 and "category_id" in again.json()["error"]["fields"]
    assert _post(story.client, f"/api/expense-categories/{c.json()['id']}/activate").json()["is_active"] is True


def test_a_expense_is_a_draft_and_draft_can_be_edited(story: Story) -> None:
    exp = make_expense(story, approve=False)
    assert exp["status"] == "draft" and exp["code"].startswith("EXP-") and exp["total_paise"] == 1000000
    res = story.client.put(f"/api/expenses/{exp['id']}", json=expense_body(first_category_cached(story), "12000", description="Rent with water"), headers=CSRF_HEADERS)
    assert res.status_code == 200 and res.json()["total_paise"] == 1200000


def test_a_expense_validation_in_plain_words(story: Story) -> None:
    cat = first_category_cached(story)
    future = (MON + timedelta(days=3)).isoformat()
    assert "expense_date" in _post(story.client, "/api/expenses", expense_body(cat, expense_date=future)).json()["error"]["fields"]
    assert "due_date" in _post(story.client, "/api/expenses", expense_body(cat, due_date=(MON - timedelta(days=2)).isoformat())).json()["error"]["fields"]
    assert _post(story.client, "/api/expenses", expense_body(cat, "0")).status_code == 422
    assert _post(story.client, "/api/expenses", expense_body(cat, "12.345")).status_code == 422


def test_a_approved_expense_cannot_be_edited(story: Story) -> None:
    exp = make_expense(story)
    res = story.client.put(f"/api/expenses/{exp['id']}", json=expense_body(first_category_cached(story), "9"), headers=CSRF_HEADERS)
    assert res.status_code == 409 and res.json()["error"]["code"] == "EXPENSE_LOCKED"


# --------------------------------------------------------------------------- B. approval


def test_b_entering_user_without_the_key_cannot_approve_own_expense(story: Story) -> None:
    clerk_client = clerk(story)
    exp = _post(clerk_client, "/api/expenses", expense_body(first_category_cached(story))).json()
    res = _post(clerk_client, f"/api/expenses/{exp['id']}/approve", {})
    assert res.status_code == 409 and res.json()["error"]["code"] == "EXPENSE_APPROVAL_REQUIRED"
    assert "ask someone" in res.json()["error"]["message"].lower()
    ok = _post(clerk_client, f"/api/expenses/{exp['id']}/approve", {"approver": ADMIN_APPROVER})
    assert ok.status_code == 200 and ok.json()["status"] == "approved" and ok.json()["approved_by"] == "System Admin"


def test_b_key_holder_may_approve_their_own_expense(story: Story) -> None:
    exp = make_expense(story)
    assert exp["status"] == "approved" and exp["entered_by"] == exp["approved_by"]


def test_b_wrong_approver_password_refused_and_five_failures_lock(story: Story) -> None:
    clerk_client = clerk(story)
    exp = _post(clerk_client, "/api/expenses", expense_body(first_category_cached(story))).json()
    bad = {"approver": {"username": "admin", "password": "wrong-password"}}
    codes = [_post(clerk_client, f"/api/expenses/{exp['id']}/approve", bad) for _ in range(5)]
    assert [r.status_code for r in codes[:4]] == [403, 403, 403, 403]
    assert codes[4].status_code == 429 and codes[4].json()["error"]["code"] == "APPROVER_LOCKED"
    locked = _post(clerk_client, f"/api/expenses/{exp['id']}/approve", {"approver": ADMIN_APPROVER})
    assert locked.status_code == 429


def test_b_only_a_draft_can_be_approved(story: Story) -> None:
    exp = make_expense(story)
    again = _post(story.client, f"/api/expenses/{exp['id']}/approve", {})
    assert again.status_code == 409 and again.json()["error"]["code"] == "EXPENSE_NOT_DRAFT"


# --------------------------------------------------------------------------- C. payments


def test_c_part_payment_and_balance_equals_view(story: Story) -> None:
    exp = make_expense(story, "10000")
    res = pay_exp(story.client, exp["id"], "4000")
    assert res.status_code == 201
    row = res.json()
    assert row["display_status"] == "partly_paid" and row["paid_paise"] == 400000 and row["outstanding_paise"] == 600000
    total, paid, out = view_row(story, exp["id"])
    assert (total, paid, out) == (1000000, 400000, 600000) and out == total - paid
    done = pay_exp(story.client, exp["id"], "6000").json()
    assert done["display_status"] == "paid" and done["outstanding_paise"] == 0
    assert view_row(story, exp["id"])[2] == 0


def test_c_overpayment_is_refused(story: Story) -> None:
    exp = make_expense(story, "1000")
    res = pay_exp(story.client, exp["id"], "1000.01")
    assert res.status_code == 409 and res.json()["error"]["code"] == "EXPENSE_OVERPAID" and res.json()["error"]["outstanding_paise"] == 100000
    assert view_row(story, exp["id"])[1] == 0


def test_c_unapproved_expense_cannot_be_paid(story: Story) -> None:
    exp = make_expense(story, approve=False)
    res = pay_exp(story.client, exp["id"], "100")
    assert res.status_code == 409 and res.json()["error"]["code"] == "EXPENSE_NOT_APPROVED"


def test_c_non_cash_needs_a_reference_and_mode_must_be_listed(story: Story) -> None:
    exp = make_expense(story, "1000")
    assert "reference" in pay_exp(story.client, exp["id"], "100", "UPI").json()["error"]["fields"]
    assert pay_exp(story.client, exp["id"], "100", "UPI", reference="UTR123").status_code == 201
    assert pay_exp(story.client, exp["id"], "100", "Barter").status_code == 422


def test_c_payment_date_rules(story: Story) -> None:
    exp = make_expense(story, "1000")
    assert pay_exp(story.client, exp["id"], "10", business_date=(MON + timedelta(days=1)).isoformat()).status_code == 422
    assert pay_exp(story.client, exp["id"], "10", business_date=(MON - timedelta(days=40)).isoformat()).status_code == 422
    assert pay_exp(story.client, exp["id"], "10", business_date=(MON - timedelta(days=2)).isoformat()).status_code == 201


# --------------------------------------------------------------------------- D. payables and cancel


def test_d_payables_list_ageing_filters_and_totals_from_view(story: Story) -> None:
    cat = first_category_cached(story)
    plans = [("1000", MON + timedelta(days=5)), ("2000", MON - timedelta(days=10)), ("3000", MON - timedelta(days=45)), ("4000", MON - timedelta(days=75)), ("5000", MON - timedelta(days=120))]
    ids = []
    for i, (amount, due) in enumerate(plans):
        e = _post(story.client, "/api/expenses", expense_body(cat, amount, payee_name=f"Vendor {i}", expense_date=min(due - timedelta(days=3), MON).isoformat(), due_date=due.isoformat())).json()
        _post(story.client, f"/api/expenses/{e['id']}/approve", {})
        ids.append(e["id"])
    pay_exp(story.client, ids[1], "500")
    data = story.client.get("/api/payables").json()
    assert [b["bucket"] for b in data["buckets"]] == ["not_due", "0-30", "31-60", "61-90", "90+"]
    assert [b["outstanding_paise"] for b in data["buckets"]] == [100000, 150000, 300000, 400000, 500000]
    assert data["total_outstanding_paise"] == 1450000 == sum(view_row(story, i)[2] for i in ids)
    assert [r["bucket"] for r in data["rows"]] == ["90+", "61-90", "31-60", "0-30", "not_due"]
    assert story.client.get("/api/payables?bucket=31-60").json()["count"] == 1
    assert story.client.get("/api/payables?q=Vendor 3").json()["count"] == 1
    assert story.client.get("/api/payables?status=partly_paid").json()["count"] == 1
    assert story.client.get(f"/api/payables?category_id={cat}").json()["count"] == 5
    assert story.client.get(f"/api/payables?date_to={(MON - timedelta(days=50)).isoformat()}").json()["count"] == 2


def test_d_fully_paid_expense_leaves_payables(story: Story) -> None:
    exp = make_expense(story, "100")
    assert story.client.get("/api/payables").json()["count"] == 1
    pay_exp(story.client, exp["id"], "100")
    assert story.client.get("/api/payables").json()["count"] == 0


def test_d_cancel_needs_reason_and_approver_and_leaves_totals(story: Story) -> None:
    clerk_client = clerk(story)
    keep = make_expense(story, "2000")
    gone = _post(clerk_client, "/api/expenses", expense_body(first_category_cached(story), "7000")).json()
    assert _post(clerk_client, f"/api/expenses/{gone['id']}/cancel", {"reason": "short"}).status_code == 422
    needs = _post(clerk_client, f"/api/expenses/{gone['id']}/cancel", {"reason": "Entered twice by mistake"})
    assert needs.status_code == 409 and needs.json()["error"]["code"] == "EXPENSE_APPROVAL_REQUIRED"
    ok = _post(clerk_client, f"/api/expenses/{gone['id']}/cancel", {"reason": "Entered twice by mistake", "approver": ADMIN_APPROVER})
    assert ok.status_code == 200 and ok.json()["status"] == "cancelled" and ok.json()["outstanding_paise"] == 0
    listing = story.client.get("/api/expenses").json()
    assert listing["totals"]["total_paise"] == 200000 and listing["total"] == 2
    assert story.client.get("/api/payables").json()["total_outstanding_paise"] == 200000
    assert story.client.get("/api/expenses?status=cancelled").json()["total"] == 1
    again = _post(story.client, f"/api/expenses/{gone['id']}/cancel", {"reason": "Entered twice by mistake"})
    assert again.status_code == 409 and keep["id"] != gone["id"]


def test_d_expense_with_payments_cannot_be_cancelled(story: Story) -> None:
    exp = make_expense(story, "500")
    pay_exp(story.client, exp["id"], "100")
    res = _post(story.client, f"/api/expenses/{exp['id']}/cancel", {"reason": "Wrong vendor chosen here"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "EXPENSE_HAS_PAYMENTS"


def test_d_expense_list_filters(story: Story) -> None:
    make_expense(story, "100", payee_name="Alpha Traders")
    make_expense(story, "200", payee_name="Beta Services", approve=False)
    assert story.client.get("/api/expenses?q=alpha").json()["total"] == 1
    assert story.client.get("/api/expenses?status=draft").json()["total"] == 1
    assert story.client.get(f"/api/expenses?date_from={(MON + timedelta(days=1)).isoformat()}").json()["total"] == 0


# --------------------------------------------------------------------------- E. day close


def sell_cash_and_upi(story: Story) -> dict:
    inv = story.issued()
    assert pay(story, "300", inv["id"], method="Cash").status_code == 201
    assert pay(story, "200", inv["id"], method="UPI", reference="UTR9001").status_code == 201
    return inv


def test_e_preview_arithmetic_by_mode(story: Story) -> None:
    sell_cash_and_upi(story)
    exp = make_expense(story, "150")
    assert pay_exp(story.client, exp["id"], "50", "Cash").status_code == 201
    p = preview(story)
    by = {m["mode"]: m for m in p["modes"]}
    assert (by["Cash"]["collected_paise"], by["Cash"]["expense_paise"], by["Cash"]["expected_paise"]) == (30000, 5000, 25000)
    assert (by["UPI"]["collected_paise"], by["UPI"]["expected_paise"]) == (20000, 20000)
    assert p["expected_cash_paise"] == 25000 and p["total_collected_paise"] == 50000 and p["total_expense_paise"] == 5000
    assert {m["mode"] for m in p["modes"]} >= {"Cash", "UPI", "Card", "Bank transfer", "Cheque"}


def test_e_cash_refund_reduces_expected_cash(story: Story) -> None:
    adv = _post(story.client, "/api/payments", {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": "1000", "method_value": "Cash"}).json()
    req = _post(story.client, "/api/refunds", {"payment_id": adv["id"], "amount_rupees": "400", "reason": "Patient asked for money back", "method_value": "Cash"}).json()
    assert _post(story.client, f"/api/refunds/{req['id']}/decision", {"decision": "approve"}).status_code == 200
    assert _post(story.client, f"/api/refunds/{req['id']}/process", {"method_value": "Cash"}).status_code == 200
    cash = next(m for m in preview(story)["modes"] if m["mode"] == "Cash")
    assert (cash["collected_paise"], cash["refunds_paise"], cash["expected_paise"]) == (100000, 40000, 60000)


def test_e_close_with_matching_counts_and_report(story: Story) -> None:
    sell_cash_and_upi(story)
    p = preview(story)
    res = _post(story.client, "/api/day-close", close_body(story, cash_counted(p)))
    assert res.status_code == 201, res.text
    row = res.json()
    assert row["status"] == "closed" and row["expected_cash_paise"] == 30000 and row["counted_cash_paise"] == 30000 and row["difference_paise"] == 0
    assert row["total_expected_paise"] == 50000 == row["total_counted_paise"] and row["closed_by"] == "System Admin"
    report = story.client.get(f"/api/day-close/{row['id']}").json()
    assert report["modes"] == row["modes"] and report["id"] == row["id"]
    hist = story.client.get("/api/day-close").json()
    assert hist["total"] == 1 and hist["items"][0]["business_date"] == MON.isoformat()


def test_e_difference_needs_a_reason(story: Story) -> None:
    sell_cash_and_upi(story)
    counted = cash_counted(preview(story))
    counted["Cash"] = "290"
    res = _post(story.client, "/api/day-close", close_body(story, counted))
    assert res.status_code == 422 and "reason" in res.json()["error"]["fields"]
    ok = _post(story.client, "/api/day-close", close_body(story, counted, reason="Ten rupees short in the drawer"))
    assert ok.status_code == 201 and ok.json()["difference_paise"] == -1000 and ok.json()["total_difference_paise"] == -1000
    cash = next(m for m in ok.json()["modes"] if m["mode"] == "Cash")
    assert cash["expected_paise"] == 30000 and cash["counted_paise"] == 29000 and cash["difference_paise"] == -1000


def test_e_other_mode_difference_also_needs_reason(story: Story) -> None:
    sell_cash_and_upi(story)
    counted = cash_counted(preview(story))
    counted["UPI"] = "250"
    assert "reason" in _post(story.client, "/api/day-close", close_body(story, counted)).json()["error"]["fields"]
    ok = _post(story.client, "/api/day-close", close_body(story, counted, reason="Machine total is higher"))
    assert ok.json()["total_difference_paise"] == 5000 and ok.json()["difference_paise"] == 0


def test_e_missing_counted_amount_is_asked_for(story: Story) -> None:
    sell_cash_and_upi(story)
    res = _post(story.client, "/api/day-close", close_body(story, {"Cash": "300"}))
    assert res.status_code == 422 and "counted.UPI" in res.json()["error"]["fields"]


def test_e_double_close_and_future_date_refused(story: Story) -> None:
    counted = cash_counted(preview(story))
    assert _post(story.client, "/api/day-close", close_body(story, counted)).status_code == 201
    again = _post(story.client, "/api/day-close", close_body(story, counted))
    assert again.status_code == 409 and again.json()["error"]["code"] == "DAY_ALREADY_CLOSED"
    future = (MON + timedelta(days=1)).isoformat()
    res = _post(story.client, "/api/day-close", {"business_date": future, "counted": {"Cash": "0"}})
    assert res.status_code == 422 and "business_date" in res.json()["error"]["fields"]
    assert preview(story, MON + timedelta(days=1))["is_future"] is True


def test_e_closed_day_blocks_payment_refund_and_expense_payment(story: Story) -> None:
    inv = sell_cash_and_upi(story)
    adv = _post(story.client, "/api/payments", {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": "500", "method_value": "Cash"}).json()
    req = _post(story.client, "/api/refunds", {"payment_id": adv["id"], "amount_rupees": "100", "reason": "Patient asked for money back", "method_value": "Cash"}).json()
    _post(story.client, f"/api/refunds/{req['id']}/decision", {"decision": "approve"})
    exp = make_expense(story, "500")
    closing = _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story))))
    assert closing.status_code == 201
    blocked_pay = pay(story, "10", inv["id"])
    assert blocked_pay.status_code == 409 and blocked_pay.json()["error"]["code"] == "BUSINESS_DATE_CLOSED"
    blocked_refund = _post(story.client, f"/api/refunds/{req['id']}/process", {"method_value": "Cash"})
    assert blocked_refund.status_code == 409 and blocked_refund.json()["error"]["code"] == "BUSINESS_DATE_CLOSED"
    blocked_exp = pay_exp(story.client, exp["id"], "10")
    assert blocked_exp.status_code == 409 and blocked_exp.json()["error"]["code"] == "BUSINESS_DATE_CLOSED"
    assert "already closed" in blocked_exp.json()["error"]["message"]


def test_e_reopen_needs_reason_and_approver_then_work_resumes(story: Story) -> None:
    inv = sell_cash_and_upi(story)
    exp = make_expense(story, "500")
    fin = story.role_client("Finance Manager", "fin1")
    row = _post(fin, "/api/day-close", close_body(story, cash_counted(preview(story, client=fin)))).json()
    assert _post(fin, f"/api/day-close/{row['id']}/reopen", {"reason": "short"}).status_code == 422
    needs = _post(fin, f"/api/day-close/{row['id']}/reopen", {"reason": "A cheque was missed in counting"})
    assert needs.status_code == 409 and needs.json()["error"]["code"] == "DAY_REOPEN_APPROVAL_REQUIRED"
    bad = _post(fin, f"/api/day-close/{row['id']}/reopen", {"reason": "A cheque was missed in counting", "approver": {"username": "admin", "password": "nope"}})
    assert bad.status_code == 403 and bad.json()["error"]["code"] == "APPROVER_INVALID"
    ok = _post(fin, f"/api/day-close/{row['id']}/reopen", {"reason": "A cheque was missed in counting", "approver": ADMIN_APPROVER})
    assert ok.status_code == 200 and ok.json()["status"] == "reopened" and ok.json()["reopen_reason"] == "A cheque was missed in counting"
    assert [h["event"] for h in ok.json()["history"]] == ["closed", "reopened"]
    assert pay_exp(story.client, exp["id"], "10").status_code == 201
    assert pay(story, "10", inv["id"]).status_code == 201
    again = _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story))))
    assert again.status_code == 201 and [h["event"] for h in again.json()["history"]] == ["closed", "reopened", "closed"]
    assert story.client.get("/api/day-close").json()["total"] == 1
    assert _post(story.client, f"/api/day-close/{row['id']}/reopen", {"reason": "Reopen it once more please"}).status_code == 200  # admin holds the key


def test_e_reopen_of_an_open_day_refused(story: Story) -> None:
    row = _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story)))).json()
    assert _post(story.client, f"/api/day-close/{row['id']}/reopen", {"reason": "Reopen to fix a count"}).status_code == 200
    again = _post(story.client, f"/api/day-close/{row['id']}/reopen", {"reason": "Reopen to fix a count"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "DAY_NOT_CLOSED"


def test_e_warnings_list_open_items_but_do_not_block(story: Story) -> None:
    story.draft()
    adv = _post(story.client, "/api/payments", {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": "500", "method_value": "Cash"}).json()
    _post(story.client, "/api/refunds", {"payment_id": adv["id"], "amount_rupees": "100", "reason": "Patient asked for money back", "method_value": "Cash"})
    with Session(story.engine) as s:  # model defaults stamp the real clock, so date these rows to the frozen business day
        s.execute(text("UPDATE invoice SET created_at = '2026-06-08 05:00:00'"))
        s.execute(text("UPDATE refund_request SET created_at = '2026-06-08 05:00:00'"))
        s.commit()
    p = preview(story)
    assert {w["kind"] for w in p["warnings"]} == {"draft_invoices", "pending_refunds"} and p["can_close"] is True
    assert _post(story.client, "/api/day-close", close_body(story, cash_counted(p))).status_code == 201


def test_e_opening_cash_comes_from_the_last_closed_day(story: Story) -> None:
    sell_cash_and_upi(story)
    assert _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story)))).status_code == 201
    nxt = MON + timedelta(days=1)
    p = preview(story, nxt)
    assert p["opening_cash_paise"] == 30000 and p["expected_cash_paise"] == 30000
    assert p["default_opening_cash_paise"] == 30000


# --------------------------------------------------------------------------- F. dashboard


def dash(story: Story, query: str = "range=month", client=None) -> dict:
    res = (client or story.client).get(f"/api/billing/dashboard?{query}")
    assert res.status_code == 200, res.text
    return res.json()


def kpi(data: dict, key: str) -> int:
    return next(k["paise"] for k in data["kpis"] if k["key"] == key)


def test_f_cards_equal_the_views(story: Story) -> None:
    inv = story.issued()
    pay(story, "400", inv["id"])
    _post(story.client, "/api/payments", {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": "250", "method_value": "Cash"})
    exp = make_expense(story, "900")
    pay_exp(story.client, exp["id"], "300")
    d = dash(story)
    with Session(story.engine) as s:
        dues = s.execute(text("SELECT COALESCE(SUM(balance_paise),0) FROM v_invoice_balance v JOIN invoice i ON i.id=v.invoice_id WHERE i.status='issued' AND v.balance_paise>0")).scalar()
        advance = s.execute(text("SELECT COALESCE(SUM(advance_held_paise),0) FROM v_patient_balance")).scalar()
        payables = s.execute(text("SELECT COALESCE(SUM(outstanding_paise),0) FROM v_expense_balance")).scalar()
    assert kpi(d, "outstanding") == dues == 60000 and kpi(d, "advance_held") == advance == 25000 and kpi(d, "payables") == payables == 60000
    assert kpi(d, "collections") == 65000 and kpi(d, "collected_today") == 65000
    assert kpi(d, "expenses") == 90000 and kpi(d, "net_cash") == 65000 - 30000
    assert d["charts"]["receivables_vs_payables"] == {"receivables_paise": 60000, "payables_paise": 60000}
    assert [m["paise"] for m in d["charts"]["collections_by_mode"]] == [65000]
    assert d["charts"]["collections_by_day"][-1] == {"date": MON.isoformat(), "collections_paise": 65000}
    assert sum(b["balance_paise"] for b in d["charts"]["ageing"]) == 60000


def test_f_dashboard_matches_billing_summary_and_receivables(story: Story) -> None:
    story.issued()
    d = dash(story)
    assert kpi(d, "outstanding") == story.client.get("/api/billing/summary").json()["outstanding_paise"] == story.client.get("/api/receivables").json()["total_outstanding_paise"]


def test_f_refunds_waivers_and_range_selector(story: Story) -> None:
    inv = story.issued()
    pay(story, "500", inv["id"])
    assert _post(story.client, f"/api/invoices/{inv['id']}/waivers", {"amount_rupees": "100", "reason_value": "Management concession"}).status_code == 201
    adv = _post(story.client, "/api/payments", {"patient_id": story.patient["id"], "kind": "advance_deposit", "amount_rupees": "300", "method_value": "Cash"}).json()
    req = _post(story.client, "/api/refunds", {"payment_id": adv["id"], "amount_rupees": "120", "reason": "Patient asked for money back", "method_value": "Cash"}).json()
    _post(story.client, f"/api/refunds/{req['id']}/decision", {"decision": "approve"})
    _post(story.client, f"/api/refunds/{req['id']}/process", {"method_value": "Cash"})
    for rng in ("today", "week", "month"):
        d = dash(story, f"range={rng}")
        assert kpi(d, "waivers") == 10000 and kpi(d, "refunds") == 12000 and kpi(d, "collections") == 80000 and kpi(d, "net_cash") == 80000 - 12000
    last = dash(story, "range=last_month")
    assert kpi(last, "collections") == 0 and kpi(last, "waivers") == 0 and last["date_to"] < MON.replace(day=1).isoformat()
    assert kpi(last, "collected_today") == 80000 and kpi(last, "outstanding") == 40000  # point in time cards do not move
    custom = dash(story, f"range=custom&date_from={MON.isoformat()}&date_to={MON.isoformat()}")
    assert kpi(custom, "collections") == 80000
    assert story.client.get("/api/billing/dashboard?range=custom").status_code == 422
    assert story.client.get(f"/api/billing/dashboard?range=custom&date_from={MON.isoformat()}&date_to={(MON - timedelta(days=1)).isoformat()}").status_code == 422
    assert story.client.get("/api/billing/dashboard?range=forever").status_code == 422


def test_f_top_services_and_each_card_links_to_its_list(story: Story) -> None:
    story.issued()
    d = dash(story)
    assert d["charts"]["top_services"][0]["revenue_paise"] == 100000
    assert {k["key"]: k["link"]["tab"] for k in d["kpis"]}["payables"] == "payables"
    assert all("tab" in k["link"] for k in d["kpis"]) and len(d["kpis"]) == 9


# --------------------------------------------------------------------------- G. exports


def parse_csv(content: bytes) -> list[list[str]]:
    assert content.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))


def xlsx_cells(content: bytes) -> list[str]:
    import re

    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert "xl/worksheets/sheet1.xml" in z.namelist()
        xml = z.read("xl/worksheets/sheet1.xml").decode()
    return re.findall(r"<(?:t|v)>([^<]*)</(?:t|v)>", xml)


def money(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"


def test_g_header_rows_business_report_period_generated(story: Story) -> None:
    exp = make_expense(story, "250")
    rows = parse_csv(story.client.get(f"/api/exports/expenses?format=csv&date_from={MON.isoformat()}&date_to={MON.isoformat()}").content)
    assert rows[0] == ["Main Centre"] and rows[1] == ["Expenses"] and rows[2] == [f"Period: {MON.isoformat()} to {MON.isoformat()}"] and rows[3][0].startswith("Generated: 2026-06-08")
    assert rows[5][:3] == ["Expense", "Date", "Category"] and rows[6][0] == exp["code"]


def test_g_expenses_and_payables_export_equal_the_screen(story: Story) -> None:
    a = make_expense(story, "1000", payee_name="Alpha")
    b = make_expense(story, "2500.50", payee_name="Beta")
    pay_exp(story.client, b["id"], "500.25")
    screen = story.client.get("/api/expenses").json()["items"]
    rows = parse_csv(story.client.get("/api/exports/expenses?format=csv").content)[6:]
    assert {r[0]: (r[8], r[9], r[10]) for r in rows} == {e["code"]: (money(e["total_paise"]), money(e["paid_paise"]), money(e["outstanding_paise"])) for e in screen}
    payables_screen = story.client.get("/api/payables").json()
    prow = parse_csv(story.client.get("/api/exports/payables?format=csv").content)[6:]
    assert [r[0] for r in prow] == [r["code"] for r in payables_screen["rows"]] and sum(float(r[10]) for r in prow) == payables_screen["total_outstanding_paise"] / 100
    assert a["code"] in [r[0] for r in prow]
    assert "2500.50" in [r[8] for r in rows] and "500.25" in [r[9] for r in rows]  # rupees with two decimals


def test_g_filters_carry_over_to_the_export(story: Story) -> None:
    make_expense(story, "100", payee_name="Alpha Traders")
    make_expense(story, "200", payee_name="Beta Services")
    rows = parse_csv(story.client.get("/api/exports/expenses?format=csv&q=alpha").content)[6:]
    assert len(rows) == 1 and rows[0][3] == "Alpha Traders"
    assert len(parse_csv(story.client.get("/api/exports/payables?format=csv&bucket=not_due").content)[6:]) == len(story.client.get("/api/payables?bucket=not_due").json()["rows"])


def test_g_invoices_payments_refunds_receivables_exports_equal_screens(story: Story) -> None:
    inv = story.issued()
    pay(story, "300", inv["id"])
    inv_rows = parse_csv(story.client.get("/api/exports/invoices?format=csv").content)[6:]
    screen = story.client.get("/api/invoices").json()["items"]
    assert [(r[0], r[6], r[9]) for r in inv_rows] == [(i["code"], money(i["total_paise"]), money(i["balance_paise"])) for i in screen]
    pay_rows = parse_csv(story.client.get("/api/exports/payments?format=csv").content)[6:]
    assert [(r[0], r[8]) for r in pay_rows] == [(p["receipt_number"], money(p["amount_paise"])) for p in story.client.get("/api/payments").json()["items"]]
    rec_rows = parse_csv(story.client.get("/api/exports/receivables?format=csv").content)[6:]
    rec = story.client.get("/api/receivables").json()
    assert [(r[0], r[12]) for r in rec_rows] == [(r["invoice_code"], money(r["balance_paise"])) for r in rec["rows"]]
    assert parse_csv(story.client.get("/api/exports/refunds?format=csv").content)[5][0] == "Request"


def test_g_day_close_and_collections_by_mode_exports(story: Story) -> None:
    sell_cash_and_upi(story)
    _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story))))
    rows = parse_csv(story.client.get("/api/exports/day_close?format=csv").content)
    hist = story.client.get("/api/day-close").json()["items"][0]
    assert rows[6][0] == hist["business_date"] and rows[6][3] == money(hist["expected_cash_paise"]) and rows[6][4] == money(hist["counted_cash_paise"])
    modes = parse_csv(story.client.get("/api/exports/collections_by_mode?format=csv&range=month").content)
    assert {(r[0], r[1]) for r in modes[6:]} == {("Cash", "300.00"), ("UPI", "200.00")}


def test_g_xlsx_is_a_real_workbook_with_the_same_numbers(story: Story) -> None:
    exp = make_expense(story, "2500.50")
    cells = xlsx_cells(story.client.get("/api/exports/expenses?format=xlsx").content)
    assert "Main Centre" in cells and "Expenses" in cells and exp["code"] in cells and "2500.50" in cells
    res = story.client.get("/api/exports/expenses?format=xlsx")
    assert res.headers["content-type"].startswith("application/vnd.openxmlformats") and "attachment" in res.headers["content-disposition"]


def test_g_csv_text_cannot_run_as_a_formula(story: Story) -> None:
    make_expense(story, "10", payee_name="=HYPERLINK(1)")
    rows = parse_csv(story.client.get("/api/exports/expenses?format=csv").content)[6:]
    assert rows[0][3] == "'=HYPERLINK(1)"


def test_g_unknown_report_and_format(story: Story) -> None:
    assert story.client.get("/api/exports/nothing?format=csv").status_code == 404
    assert story.client.get("/api/exports/expenses?format=pdf").status_code == 422


# --------------------------------------------------------------------------- H. permissions and audit


def test_h_reception_sees_none_of_it(story: Story) -> None:
    rec = story.role_client("Reception", "rec1")
    for method, url in (("get", "/api/expenses"), ("get", "/api/payables"), ("get", "/api/expense-categories"), ("get", f"/api/day-close/preview?business_date={MON.isoformat()}"),
                        ("get", "/api/day-close"), ("get", "/api/billing/dashboard"), ("get", "/api/exports/expenses?format=csv"), ("get", "/api/exports/day_close?format=csv"),
                        ("get", "/api/exports/invoices?format=csv")):
        res = getattr(rec, method)(url)
        assert res.status_code == 403 and res.json()["error"]["code"] == "PERMISSION_DENIED", url
    assert _post(rec, "/api/expenses", expense_body(1)).status_code == 403
    assert _post(rec, "/api/day-close", {"business_date": MON.isoformat(), "counted": {"Cash": "0"}}).status_code == 403
    assert _post(rec, "/api/expense-categories", {"name": "Nope", "kind": "other"}).status_code == 403


def test_h_finance_manager_gets_all_of_b4_by_default(story: Story) -> None:
    fin = story.role_client("Finance Manager", "fin1")
    cat = _post(fin, "/api/expense-categories", {"name": "Fin category", "kind": "other"})
    assert cat.status_code == 201
    exp = _post(fin, "/api/expenses", expense_body(cat.json()["id"])).json()
    assert _post(fin, f"/api/expenses/{exp['id']}/approve", {}).status_code == 200  # holds approve.expense
    assert pay_exp(fin, exp["id"], "100").status_code == 201
    assert fin.get("/api/payables").status_code == 200 and fin.get("/api/billing/dashboard").status_code == 200
    assert _post(fin, "/api/day-close", close_body(story, cash_counted(preview(story, client=fin, opening="1000")), opening_cash_rupees="1000")).status_code == 201
    for rep in ("expenses", "payables", "day_close", "invoices", "payments", "refunds", "receivables", "collections_by_mode"):
        assert fin.get(f"/api/exports/{rep}?format=csv").status_code == 200, rep


def test_h_view_only_user_cannot_write(story: Story) -> None:
    role = _post(story.client, "/api/roles", {"name": "Expense Viewer"}).json()
    story.client.put(f"/api/roles/{role['id']}/permissions", json={"grants": [{"permission_key": "billing.expenses", "level": "view"}]}, headers=CSRF_HEADERS)
    viewer = story.role_client("Expense Viewer", "viewer1")
    assert viewer.get("/api/expenses").status_code == 200
    assert _post(viewer, "/api/expenses", expense_body(first_category_cached(story))).status_code == 403
    assert viewer.get("/api/exports/payables?format=csv").status_code == 200
    assert viewer.get("/api/exports/day_close?format=csv").status_code == 403


def test_h_every_money_write_is_audited(story: Story) -> None:
    inv = story.issued()
    exp = make_expense(story, "500")
    pay_exp(story.client, exp["id"], "100")
    gone = make_expense(story, "50", approve=False)
    _post(story.client, f"/api/expenses/{gone['id']}/cancel", {"reason": "Entered by mistake today"})
    row = _post(story.client, "/api/day-close", close_body(story, cash_counted(preview(story, opening="1000")), opening_cash_rupees="1000")).json()
    _post(story.client, f"/api/day-close/{row['id']}/reopen", {"reason": "Reopen to add a late entry"})
    story.client.get("/api/exports/expenses?format=csv")
    actions = audit_actions(story)
    for needed in ("expense_category.created", "expense.created", "expense.approved", "expense.payment_recorded", "expense.cancelled", "day_close.closed", "day_close.reopened", "export.downloaded"):
        assert needed in actions, needed
    with Session(story.engine) as s:
        rows = s.execute(text("SELECT action, entity_type, entity_id, staff_id FROM audit_log WHERE action IN ('expense.payment_recorded','day_close.closed')")).all()
    assert all(r[2] and r[3] for r in rows) and inv["id"]


def test_e_negative_cash_needs_an_opening_cash_figure(story: Story) -> None:
    exp = make_expense(story, "500")
    pay_exp(story.client, exp["id"], "100")
    p = preview(story)
    assert p["expected_cash_paise"] == -10000
    res = _post(story.client, "/api/day-close", close_body(story, {"Cash": "0", "UPI": "0", "Card": "0", "Bank transfer": "0", "Cheque": "0", "Other": "0"}))
    assert res.status_code in (409, 422)
    withopen = preview(story, opening="500")
    assert withopen["expected_cash_paise"] == 40000 and withopen["opening_cash_paise"] == 50000


def test_e_check_endpoint_shows_differences_without_saving(story: Story) -> None:
    sell_cash_and_upi(story)
    counted = cash_counted(preview(story))
    counted["Cash"] = "290"
    res = _post(story.client, "/api/day-close/check", close_body(story, counted))
    assert res.status_code == 200
    data = res.json()
    assert data["reason_required"] is True and data["total_difference_paise"] == -1000
    assert next(m for m in data["modes"] if m["mode"] == "Cash")["difference_paise"] == -1000
    assert story.client.get("/api/day-close").json()["total"] == 0  # nothing was saved
    assert _post(story.client, "/api/day-close/check", close_body(story, {"Cash": "300"})).status_code == 422


def test_e_non_cash_modes_are_not_reduced_by_expense_payments(story: Story) -> None:
    sell_cash_and_upi(story)
    exp = make_expense(story, "500")
    assert pay_exp(story.client, exp["id"], "100", "UPI", reference="UTR55").status_code == 201
    upi = next(m for m in preview(story)["modes"] if m["mode"] == "UPI")
    assert (upi["collected_paise"], upi["expense_paise"], upi["expected_paise"]) == (20000, 10000, 20000)
