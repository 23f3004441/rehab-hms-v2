"""Billing: invoices, discounts, payments, waivers, advances, refunds, packages, follow-ups and corporate consolidation."""
from __future__ import annotations

from datetime import timedelta

from .core import ADMIN_PASSWORD, ADMIN_USER, Ctx, call, rupees, try_call
from .patients import _method

APPROVER = {"username": ADMIN_USER, "password": ADMIN_PASSWORD}


def balance(client, invoice_id: int) -> int:
    return call(client, "GET", f"/api/invoices/{invoice_id}")["totals"]["balance_paise"]


def bill_visit(ctx: Ctx, client, appt: dict, day, old: bool = False) -> None:
    """Invoice one completed visit. Package covered visits are not billable, and corporate patients bill to the account."""
    rng = ctx.rng
    patient = appt["patient"]
    source = "session" if appt["kind"] == "session" else "consultation"
    item = {"source_type": source, "source_id": appt["id"]}
    discount = None
    roll = rng.random()
    if roll < 0.08:
        discount = {"type": "percent", "percent": str(rng.choice([5, 10])), "reason_value": "Promotional"}
    elif roll < 0.13:
        discount = {"type": "percent", "percent": str(rng.choice([15, 20, 25])), "reason_value": "Management concession"}
    body = {"patient_id": patient["id"], "items": [{**item, **({"discount": discount} if discount else {})}]}
    if discount and discount["percent"] not in ("5", "10"):
        body["approver"] = APPROVER
        ctx.bump("discount_above_threshold")
    elif discount:
        ctx.bump("discount_within_threshold")
    ok, inv = try_call(client, "POST", "/api/invoices", body)
    if not ok and discount:
        ok, inv = try_call(client, "POST", "/api/invoices", {"patient_id": patient["id"], "items": [item]})
    if not ok:
        return
    issue_body = {} if patient["corporate_id"] else {"due_date": (day + timedelta(days=7)).isoformat()}
    ok, inv = try_call(client, "POST", f"/api/invoices/{inv['id']}/issue", issue_body)
    if not ok:
        return
    ctx.bump("invoices")
    if patient["corporate_id"]:
        ctx.bump("corporate_invoices")
        return
    roll = rng.random() * (0.35 if old else 1.0) + (0.65 if old else 0.0)
    due = inv["totals"]["balance_paise"]
    if due <= 0:
        return
    if roll < 0.50:
        pay(ctx, client, patient, inv["id"], due)
    elif roll < 0.68:
        pay(ctx, client, patient, inv["id"], max(100, (due * rng.randint(35, 70) // 100) // 100 * 100))
        ctx.open_invoices.append({"id": inv["id"], "patient": patient, "settle": day + timedelta(days=rng.randint(3, 30)) if rng.random() < 0.5 else None})
    else:
        ctx.open_invoices.append({"id": inv["id"], "patient": patient, "settle": day + timedelta(days=rng.randint(1, 25)) if rng.random() < (0.1 if old else 0.6) else None})


def pay(ctx: Ctx, client, patient: dict, invoice_id: int, paise: int) -> dict | None:
    method, ref = _method(ctx)
    body = {"patient_id": patient["id"], "kind": "payment", "amount_rupees": rupees(paise), "method_value": method,
            "allocations": [{"invoice_id": invoice_id, "amount_rupees": rupees(paise)}]}
    if ref:
        body["reference"] = ref
    ok, data = try_call(client, "POST", "/api/payments", body)
    if ok:
        ctx.bump("payments")
        ctx.bump(f"payments_{method.lower()}")
    return data if ok else None


def settle_due(ctx: Ctx, client, day) -> None:
    """Patients who promised to pay settle their balance on a later day; the rest stay open and age."""
    keep = []
    for rec in ctx.open_invoices:
        if rec["settle"] is not None and rec["settle"] <= day:
            ok, bal = try_call(client, "GET", f"/api/invoices/{rec['id']}")
            due = bal["totals"]["balance_paise"] if ok else 0
            if due > 0:
                pay(ctx, client, rec["patient"], rec["id"], due)
            continue
        keep.append(rec)
    ctx.open_invoices = keep


def advance_deposit(ctx: Ctx, client, patient: dict, paise: int) -> dict | None:
    ok, data = try_call(client, "POST", "/api/payments", {"patient_id": patient["id"], "kind": "advance_deposit", "amount_rupees": rupees(paise), "method_value": "Cash"})
    if ok:
        ctx.bump("advances")
        ctx.advances.append({"payment": data, "patient": patient, "paise": paise})
    return data if ok else None


def refund_advance(ctx: Ctx, desk, admin, rec: dict, plan: str) -> None:
    """plan: pending (left waiting), approved (decision only), processed (approved and paid out)."""
    ok, req = try_call(desk, "POST", "/api/refunds", {"payment_id": rec["payment"]["id"], "amount_rupees": rupees(rec["paise"] // 2), "reason": "Patient asked for money back", "method_value": "Cash"})
    if not ok:
        return
    ctx.bump("refund_requests")
    if plan == "pending":
        return
    ok, _ = try_call(admin, "POST", f"/api/refunds/{req['id']}/decision", {"decision": "approve", "approver": APPROVER})
    if not ok:
        return
    ctx.bump("refunds_approved")
    if plan == "processed":
        ok, _ = try_call(admin, "POST", f"/api/refunds/{req['id']}/process", {"method_value": "Cash"})
        ctx.bump("refunds_processed", 1 if ok else 0)


def waive_some(ctx: Ctx, finance, day, limit: int) -> None:
    done = 0
    for rec in list(ctx.open_invoices):
        if done >= limit:
            break
        ok, inv = try_call(finance, "GET", f"/api/invoices/{rec['id']}")
        if not ok or inv["totals"]["balance_paise"] < 20000:
            continue
        amount = inv["totals"]["balance_paise"] // 2 // 100 * 100
        ok, _ = try_call(finance, "POST", f"/api/invoices/{rec['id']}/waivers", {"amount_rupees": rupees(amount), "reason_value": "Management concession", "approver": APPROVER})
        if ok:
            ctx.bump("waivers")
            done += 1


def sell_package(ctx: Ctx, client, patient: dict, package: dict, day, pay_mode: str) -> dict | None:
    ok, sale = try_call(client, "POST", "/api/packages/sales", {"patient_id": patient["id"], "package_id": package["id"], "issue": True})
    if not ok:
        return None
    ctx.bump("packages_sold")
    inv_id = sale["invoice"]["id"]
    total = sale["invoice"]["totals"]["balance_paise"] if "totals" in sale["invoice"] else 0
    if pay_mode == "full" and total:
        pay(ctx, client, patient, inv_id, total)
    elif pay_mode == "part" and total:
        pay(ctx, client, patient, inv_id, total // 2 // 100 * 100)
    patient["package"] = sale["id"]
    return sale


def followups(ctx: Ctx, client, day, count: int, due_today: int = 0) -> None:
    """Promises to pay: future dates now become overdue as the history moves on; some are due today."""
    rng = ctx.rng
    pool = [r for r in ctx.open_invoices if r["settle"] is None] or ctx.open_invoices
    rng.shuffle(pool)
    made = 0
    for rec in pool:
        if made >= count + due_today:
            break
        ok, inv = try_call(client, "GET", f"/api/invoices/{rec['id']}")
        if not ok or inv["totals"]["balance_paise"] <= 0:
            continue
        promised = day if made < due_today else day + timedelta(days=rng.randint(2, 6))
        body = {"invoice_id": rec["id"], "channel": rng.choice(["call", "visit"]), "outcome": "Spoke to patient, will pay soon", "status": "promised",
                "promised_on": promised.isoformat(), "promised_rupees": rupees(inv["totals"]["balance_paise"]), "next_followup_on": promised.isoformat()}
        ok, _ = try_call(client, "POST", "/api/receivables/followups", body)
        if ok:
            ctx.bump("followups")
            made += 1


def consolidate(ctx: Ctx, client, account_id: int, start, end, pay_part: bool) -> None:
    ok, ci = try_call(client, "POST", f"/api/corporate/accounts/{account_id}/consolidated", {"period_from": start.isoformat(), "period_to": end.isoformat()})
    if not ok:
        return
    ctx.bump("consolidated")
    ok, issued = try_call(client, "POST", f"/api/corporate/consolidated/{ci['id']}/issue", {})
    if ok and pay_part:
        det = call(client, "GET", f"/api/corporate/consolidated/{ci['id']}")
        part = det["totals"]["balance_paise"] // 2 // 100 * 100
        if part > 0:
            ok, _ = try_call(client, "POST", f"/api/corporate/consolidated/{ci['id']}/payments", {"amount_rupees": rupees(part), "method_value": "Cash"})
            ctx.bump("corporate_payments", 1 if ok else 0)
