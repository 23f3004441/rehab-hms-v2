"""Expenses, payables and daily close for the demo, all through the real endpoints."""
from __future__ import annotations

from datetime import timedelta

from .billing_flow import APPROVER
from .core import Ctx, call, rupees, try_call
from .patients import _method

VENDORS = ["Sample Property Holdings", "Demo Power and Water", "Example Medical Supplies", "Model Office Mart", "Test Cleaning Services", "Sample Equipment Traders", "Demo Software Works", "Example Marketing Studio"]
NOTES = ["Monthly charge", "Quarterly supply", "Service visit", "Consumables restock", "Annual licence", "Repairs and upkeep"]


# The first expenses of a run cover every state: draft, paid in full, part paid, cancelled, approved and unpaid.
FIRST_PLAN = [(0.05, 0.9), (0.5, 0.2), (0.5, 0.5), (0.15, 0.9), (0.5, 0.9)]


def setup_categories(ctx: Ctx) -> None:
    cats = call(ctx.client("admin"), "GET", "/api/expense-categories")
    ctx.exp_categories = [c["id"] for c in cats if c["is_active"]]
    ok, extra = try_call(ctx.client("admin"), "POST", "/api/expense-categories", {"name": "Demo patient amenities", "kind": "other"})
    if ok:
        ctx.exp_categories.append(extra["id"])


def expense_day(ctx: Ctx, fin, day, light: bool) -> None:
    """Enter one expense on this day: some stay draft, some are approved, some are cancelled, the rest are paid later."""
    rng = ctx.rng
    if rng.random() > (0.55 if light else 0.6):
        return
    seq = ctx.stats.get("expenses", 0)
    forced = seq < len(FIRST_PLAN) and not light
    roll, fate = FIRST_PLAN[seq] if forced else (rng.random(), rng.random())
    amount = rng.choice([2500, 4200, 6800, 9500, 12000, 18500, 26000, 41000])
    due = day + timedelta(days=rng.choice([7, 15, 30, 45]))
    body = {"expense_date": day.isoformat(), "category_id": rng.choice(ctx.exp_categories), "payee_name": rng.choice(VENDORS), "description": rng.choice(NOTES),
            "amount_rupees": str(amount), "bill_reference": f"DEMO-{rng.randint(1000, 9999)}", "due_date": due.isoformat()}
    ok, exp = try_call(fin, "POST", "/api/expenses", body)
    if not ok:
        return
    ctx.bump("expenses")
    if roll < 0.12:
        ctx.bump("expenses_draft")
        return
    if roll < 0.20:
        ok, _ = try_call(fin, "POST", f"/api/expenses/{exp['id']}/cancel", {"reason": "Entered twice by mistake in the demo", "approver": APPROVER})
        ctx.bump("expenses_cancelled", 1 if ok else 0)
        return
    ok, _ = try_call(fin, "POST", f"/api/expenses/{exp['id']}/approve", {})
    if not ok:
        return
    ctx.bump("expenses_approved")
    if fate < 0.40:
        ctx.exp_due.append({"id": exp["id"], "pay_on": day + timedelta(days=1 if forced else rng.randint(2, 20)), "share": 1.0})
    elif fate < 0.62:
        ctx.exp_due.append({"id": exp["id"], "pay_on": day + timedelta(days=1 if forced else rng.randint(2, 20)), "share": 0.4})


def pay_due_expenses(ctx: Ctx, fin, day) -> None:
    keep = []
    for rec in ctx.exp_due:
        if rec["pay_on"] > day:
            keep.append(rec)
            continue
        ok, e = try_call(fin, "GET", f"/api/expenses/{rec['id']}")
        if not ok or e["outstanding_paise"] <= 0:
            continue
        paise = e["outstanding_paise"] if rec["share"] >= 1 else max(100, e["outstanding_paise"] * 4 // 10 // 100 * 100)
        method, ref = _method(ctx)
        body = {"amount_rupees": rupees(paise), "method_value": method, "reference": ref}
        ok, _ = try_call(fin, "POST", f"/api/expenses/{rec['id']}/payments", body)
        if ok:
            ctx.bump("expense_payments")
            ctx.bump("expenses_paid_full" if rec["share"] >= 1 else "expenses_paid_part")
    ctx.exp_due = keep


def close_day_end(ctx: Ctx, fin, day, small_difference: bool) -> bool:
    """Close the business day from the preview. One chosen day is a little short in cash, with a reason."""
    ok, p = try_call(fin, "GET", f"/api/day-close/preview?business_date={day.isoformat()}")
    if not ok or p["close"] is not None and p["close"]["status"] == "closed":
        return False
    opening = p["opening_cash_paise"]
    body_extra: dict = {}
    if p["expected_cash_paise"] < 0:
        opening = opening + (-(p["expected_cash_paise"]) // 100 + 10) * 100  # the float topped up so the drawer is not negative
        body_extra["opening_cash_rupees"] = rupees(opening)
        ok, p = try_call(fin, "GET", f"/api/day-close/preview?business_date={day.isoformat()}&opening_cash_rupees={rupees(opening)}")
        if not ok:
            return False
    counted = {m["mode"]: rupees(m["expected_paise"]) for m in p["modes"] }
    reason = None
    cash = next(m for m in p["modes"] if m["is_cash"])
    if small_difference and cash["expected_paise"] >= 5000:
        counted[cash["mode"]] = rupees(cash["expected_paise"] - 5000)
        reason = "Cash drawer is Rs. 50 short, counted twice"
    ok, _ = try_call(fin, "POST", "/api/day-close", {"business_date": day.isoformat(), "counted": counted, "reason": reason, **body_extra})
    if ok:
        ctx.bump("days_closed")
        ctx.bump("days_closed_with_difference", 1 if reason else 0)
    return ok
