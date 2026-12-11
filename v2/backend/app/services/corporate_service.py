"""Billing B-3: corporate accounts, contracted rates, patient links, corporate payments, consolidated invoices, statements."""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.money import format_paise_plain
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError, escape_like
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import (
    ConsolidatedInvoice,
    ConsolidatedInvoiceItem,
    CorporateAccount,
    CorporateRate,
    CreditNote,
    Invoice,
    InvoiceWaiver,
    Payment,
    PaymentAllocation,
    Refund,
)
from app.models.catalogues import ServiceItem
from app.models.patients import Patient
from app.schemas.collections import PaymentCreateRequest
from app.schemas.corporate import (
    ConsolidatedCreateRequest,
    CorporateAccountRequest,
    CorporatePaymentRequest,
    CorporateRateRequest,
)
from app.services import collections_service, receivable_service

_ORDER = {"invoice": 0, "invoice_void": 1, "credit_note": 2, "waiver": 3, "payment": 4, "payment_reversed": 5, "refund": 6}
_LABELS = {
    "invoice": "Invoice issued", "invoice_void": "Invoice voided", "credit_note": "Credit note", "waiver": "Waiver",
    "payment": "Payment received", "payment_reversed": "Payment reversed", "refund": "Refund paid",
}


def _err(code_status: int, code: str, message: str, **extra: Any) -> AppError:
    return AppError(code_status, code, message, extra=extra or None)


def _today(ctx: CurrentUser) -> date:
    return config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _local(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _get_account(db: Session, ctx: CurrentUser, account_id: int) -> CorporateAccount:
    acct = db.scalar(select(CorporateAccount).where(CorporateAccount.id == account_id, CorporateAccount.branch_id == ctx.branch_id))
    if acct is None:
        raise _err(status.HTTP_404_NOT_FOUND, "CORPORATE_NOT_FOUND", "Corporate account not found.")
    return acct


def corporate_balance(db: Session, account_id: int) -> dict:
    """Billed, paid and outstanding for a corporate account, read from v_corporate_balance."""
    row = db.execute(
        text("SELECT billed_paise, paid_paise, outstanding_paise FROM v_corporate_balance WHERE corporate_account_id = :c"), {"c": account_id}
    ).one()
    return {"billed_paise": int(row[0]), "paid_paise": int(row[1]), "outstanding_paise": int(row[2])}


def _account_out(db: Session, a: CorporateAccount) -> dict:
    linked = db.scalar(select(func.count()).select_from(Patient).where(Patient.corporate_account_id == a.id))
    return {
        "id": a.id, "code": a.code, "name": a.name, "contact_person": a.contact_person, "phone": a.phone, "email": a.email,
        "address": a.address, "credit_period_days": a.credit_period_days, "status": a.status,
        "patient_count": int(linked or 0), **corporate_balance(db, a.id),
    }


def list_accounts(db: Session, ctx: CurrentUser, *, q: str | None, include_inactive: bool) -> list[dict]:
    stmt = select(CorporateAccount).where(CorporateAccount.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(CorporateAccount.status == "active")
    if q:
        stmt = stmt.where(CorporateAccount.name.ilike(f"%{escape_like(q.strip())}%", escape="\\") | CorporateAccount.code.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    return [_account_out(db, a) for a in db.scalars(stmt.order_by(CorporateAccount.name)).all()]


def upsert_account(db: Session, ctx: CurrentUser, payload: CorporateAccountRequest, account_id: int | None) -> dict:
    dup = db.scalar(
        select(CorporateAccount.id).where(
            CorporateAccount.branch_id == ctx.branch_id, func.lower(CorporateAccount.name) == payload.name.lower(), CorporateAccount.id != (account_id or 0)
        )
    )
    if dup is not None:
        raise FieldValidationError({"name": "A corporate account with this name already exists."})
    if account_id is None:
        row = CorporateAccount(code=next_code(db, CODE_PREFIXES["corporate_account"]), branch_id=ctx.branch_id, created_by_staff_id=ctx.staff_id)
        db.add(row)
        before = None
    else:
        row = _get_account(db, ctx, account_id)
        before = _account_out(db, row)
    row.name, row.contact_person, row.phone, row.email, row.address = payload.name, payload.contact_person, payload.phone, payload.email, payload.address
    row.credit_period_days, row.status = payload.credit_period_days, payload.status
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    after = _account_out(db, row)
    write_audit(db, ctx, action="corporate.create" if account_id is None else "corporate.update", entity_type="corporate_account", entity_id=row.id, before=before, after=after)
    return after


def link_patient(db: Session, ctx: CurrentUser, account_id: int, patient_id: int, linked: bool) -> dict:
    acct = _get_account(db, ctx, account_id)
    patient = db.get(Patient, patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    if linked and acct.status != "active":
        raise _err(status.HTTP_409_CONFLICT, "CORPORATE_INACTIVE", "This corporate account is inactive.")
    before = patient.corporate_account_id
    patient.corporate_account_id = acct.id if linked else None
    patient.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="corporate.link_patient" if linked else "corporate.unlink_patient", entity_type="patient", entity_id=patient.id,
        before={"corporate_account_id": before}, after={"corporate_account_id": patient.corporate_account_id}, patient_id=patient.id,
    )
    return _account_out(db, acct)


# --------------------------------------------------------------------------- contracted rates


def _rate_out(db: Session, r: CorporateRate) -> dict:
    svc = db.get(ServiceItem, r.service_item_id)
    return {
        "id": r.id, "corporate_account_id": r.corporate_account_id, "service_item_id": r.service_item_id,
        "service_name": svc.name if svc else None, "standard_price_paise": svc.price_paise if svc else None,
        "price_paise": r.price_paise, "effective_from": r.effective_from.isoformat(),
        "effective_to": r.effective_to.isoformat() if r.effective_to else None,
    }


def list_rates(db: Session, ctx: CurrentUser, account_id: int) -> list[dict]:
    _get_account(db, ctx, account_id)
    rows = db.scalars(select(CorporateRate).where(CorporateRate.corporate_account_id == account_id).order_by(CorporateRate.service_item_id, CorporateRate.effective_from.desc())).all()
    return [_rate_out(db, r) for r in rows]


def create_rate(db: Session, ctx: CurrentUser, account_id: int, payload: CorporateRateRequest) -> dict:
    """Append a contracted rate. Same service and start date, or an overlapping range, is refused (an open earlier rate is closed)."""
    _get_account(db, ctx, account_id)
    svc = db.scalar(select(ServiceItem).where(ServiceItem.id == payload.service_item_id, ServiceItem.branch_id == ctx.branch_id))
    if svc is None:
        raise FieldValidationError({"service_item_id": "Pick a service from the list."})
    existing = db.scalars(select(CorporateRate).where(CorporateRate.corporate_account_id == account_id, CorporateRate.service_item_id == svc.id)).all()
    nf, nt = payload.effective_from, payload.effective_to
    if any(r.effective_from == nf for r in existing):
        raise _err(status.HTTP_409_CONFLICT, "RATE_DUPLICATE", "A contracted rate for this service already starts on that date.")
    to_close: list[CorporateRate] = []
    for r in existing:
        overlaps = nf <= (r.effective_to or date.max) and r.effective_from <= (nt or date.max)
        if not overlaps:
            continue
        if r.effective_to is None and r.effective_from < nf:
            to_close.append(r)
            continue
        raise _err(status.HTTP_409_CONFLICT, "RATE_OVERLAP", "This contracted rate overlaps another one for the same service.", overlapping_rate_id=r.id)
    closed = [{"id": r.id, "effective_to": None} for r in to_close]
    for r in to_close:
        r.effective_to = nf - timedelta(days=1)
    row = CorporateRate(
        corporate_account_id=account_id, service_item_id=svc.id, price_paise=payload.price_paise(), effective_from=nf, effective_to=nt,
        created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    write_audit(db, ctx, action="corporate_rate.create", entity_type="corporate_rate", entity_id=row.id, before={"closed_rates": closed} if closed else None, after=_rate_out(db, row))
    return _rate_out(db, row)


# --------------------------------------------------------------------------- corporate payments


def record_corporate_payment(db: Session, ctx: CurrentUser, account_id: int, payload: CorporatePaymentRequest) -> dict:
    """A corporate payment is allocated in full to invoices billed to that account (one payment, many patients' invoices)."""
    acct = _get_account(db, ctx, account_id)
    amount = payload.amount_paise()
    collections_service._method_ok(db, payload.method_value)
    if collections_service._needs_reference(payload.method_value) and not payload.reference:
        raise FieldValidationError({"reference": "Enter the transaction, cheque or card reference."})
    today = collections_service._today(ctx)
    bdate = payload.business_date or today
    if bdate > today:
        raise FieldValidationError({"business_date": "The payment date cannot be in the future."})
    if bdate < today - timedelta(days=collections_service.BACKDATE_LIMIT_DAYS):
        raise FieldValidationError({"business_date": "The payment date is too far back."})
    collections_service._assert_open_date(db, ctx, bdate)
    seen: set[int] = set()
    allocations: list[tuple[Invoice, int]] = []
    total = 0
    for idx, alloc in enumerate(payload.allocations):
        if alloc.invoice_id in seen:
            raise FieldValidationError({f"allocations.{idx}.invoice_id": "The same invoice is listed twice."})
        seen.add(alloc.invoice_id)
        inv = db.scalar(select(Invoice).where(Invoice.id == alloc.invoice_id, Invoice.branch_id == ctx.branch_id))
        if inv is None or inv.corporate_account_id != acct.id or inv.status != "issued":
            raise FieldValidationError({f"allocations.{idx}.invoice_id": "Choose issued invoices billed to this corporate account."})
        part = alloc.amount_paise()
        balance = collections_service._invoice_row(db, inv.id)["balance_paise"]
        if part > balance:
            raise _err(status.HTTP_409_CONFLICT, "ALLOCATION_EXCEEDS_BALANCE", f"{inv.code} has only {balance / 100:.2f} rupees due. A payment cannot be allocated above the balance.", invoice_id=inv.id)
        allocations.append((inv, part))
        total += part
    if total != amount:
        raise FieldValidationError({"amount_rupees": "The amount must equal the total allocated to invoices."})
    payment = Payment(
        code=next_code(db, CODE_PREFIXES["payment"]), branch_id=ctx.branch_id, patient_id=None, corporate_account_id=acct.id,
        business_date=bdate, received_at=config_mod.utc_now(), amount_paise=amount, method_value=payload.method_value,
        reference=payload.reference, kind="payment", status="valid", received_by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id,
    )
    db.add(payment)
    db.flush()
    for inv, part in allocations:
        db.add(PaymentAllocation(payment_id=payment.id, invoice_id=inv.id, amount_paise=part, created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id))
    db.flush()
    write_audit(
        db, ctx, action="payment.record", entity_type="payment", entity_id=payment.id,
        after={"receipt_number": payment.code, "corporate_account_id": acct.id, "amount_paise": amount, "method_value": payment.method_value, "allocations": [{"invoice_id": i.id, "amount_paise": a} for i, a in allocations]},
    )
    return collections_service._payment_out(db, ctx, payment)


# --------------------------------------------------------------------------- consolidated invoices


def _consolidated_out(db: Session, ctx: CurrentUser, ci: ConsolidatedInvoice) -> dict:
    acct = db.get(CorporateAccount, ci.corporate_account_id)
    inv_ids = [r[0] for r in db.execute(select(ConsolidatedInvoiceItem.invoice_id).where(ConsolidatedInvoiceItem.consolidated_invoice_id == ci.id)).all()]
    rows = []
    t_total = t_credit = t_paid = t_balance = 0
    for inv in db.scalars(select(Invoice).where(Invoice.id.in_(inv_ids)).order_by(Invoice.id)).all() if inv_ids else []:
        total, paid, bal, credit, waived = db.execute(
            text("SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}
        ).one()
        patient = db.get(Patient, inv.patient_id)
        rows.append(
            {
                "invoice_id": inv.id, "invoice_code": inv.code, "patient_code": patient.code if patient else None,
                "patient_name": patient.full_name if patient else None, "invoice_date": _local(ctx, inv.issued_at).isoformat() if inv.issued_at else None,
                "due_date": inv.due_date.isoformat() if inv.due_date else None, "total_paise": total, "credit_paise": credit,
                "waived_paise": waived, "paid_paise": paid, "balance_paise": bal,
            }
        )
        t_total += total
        t_credit += credit
        t_paid += paid
        t_balance += bal
    from app.core.settings_registry import get_setting
    from app.models.foundation import Branch

    branch = db.get(Branch, ctx.branch_id)
    return {
        "id": ci.id, "code": ci.code, "status": ci.status,
        "corporate_account": {"id": acct.id, "code": acct.code, "name": acct.name, "address": acct.address, "credit_period_days": acct.credit_period_days},
        "period_from": ci.period_from.isoformat(), "period_to": ci.period_to.isoformat(),
        "issued_at": ci.issued_at.isoformat() if ci.issued_at else None,
        "invoices": rows,
        "totals": {"total_paise": t_total, "credit_paise": t_credit, "paid_paise": t_paid, "balance_paise": t_balance, "invoice_count": len(rows)},
        "centre": {
            "name": branch.name if branch else "",
            "letterhead_lines": get_setting(db, ctx.branch_id, "print_letterhead_lines"),
            "footer": get_setting(db, ctx.branch_id, "print_receipt_footer"),
        },
    }


def _get_consolidated(db: Session, ctx: CurrentUser, consolidated_id: int) -> ConsolidatedInvoice:
    ci = db.scalar(select(ConsolidatedInvoice).where(ConsolidatedInvoice.id == consolidated_id, ConsolidatedInvoice.branch_id == ctx.branch_id))
    if ci is None:
        raise _err(status.HTTP_404_NOT_FOUND, "CONSOLIDATED_NOT_FOUND", "Consolidated invoice not found.")
    return ci


def create_consolidated(db: Session, ctx: CurrentUser, account_id: int, payload: ConsolidatedCreateRequest) -> dict:
    """Combine the account's issued invoices dated in the period that are not already in a consolidated invoice."""
    acct = _get_account(db, ctx, account_id)
    taken = set(
        db.scalars(
            select(ConsolidatedInvoiceItem.invoice_id).join(ConsolidatedInvoice, ConsolidatedInvoice.id == ConsolidatedInvoiceItem.consolidated_invoice_id).where(ConsolidatedInvoice.status != "void")
        ).all()
    )
    picked = [
        inv for inv in db.scalars(select(Invoice).where(Invoice.corporate_account_id == acct.id, Invoice.status == "issued", Invoice.branch_id == ctx.branch_id).order_by(Invoice.id)).all()
        if inv.id not in taken and payload.period_from <= _local(ctx, inv.issued_at) <= payload.period_to
    ]
    if not picked:
        raise _err(status.HTTP_409_CONFLICT, "NOTHING_TO_CONSOLIDATE", "There are no unconsolidated issued invoices for this account in that period.")
    ci = ConsolidatedInvoice(
        code=next_code(db, CODE_PREFIXES["consolidated_invoice"]), branch_id=ctx.branch_id, corporate_account_id=acct.id,
        period_from=payload.period_from, period_to=payload.period_to, status="draft", created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id,
    )
    db.add(ci)
    db.flush()
    for inv in picked:
        db.add(ConsolidatedInvoiceItem(consolidated_invoice_id=ci.id, invoice_id=inv.id, created_by_staff_id=ctx.staff_id))
    db.flush()
    write_audit(db, ctx, action="consolidated.create", entity_type="consolidated_invoice", entity_id=ci.id, after={"code": ci.code, "invoices": [i.code for i in picked], "period": [payload.period_from.isoformat(), payload.period_to.isoformat()]})
    return _consolidated_out(db, ctx, ci)


def issue_consolidated(db: Session, ctx: CurrentUser, consolidated_id: int) -> dict:
    ci = _get_consolidated(db, ctx, consolidated_id)
    if ci.status != "draft":
        raise _err(status.HTTP_409_CONFLICT, "CONSOLIDATED_NOT_DRAFT", "Only a draft consolidated invoice can be issued.")
    ci.status = "issued"
    ci.issued_at = config_mod.utc_now()
    ci.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(db, ctx, action="consolidated.issue", entity_type="consolidated_invoice", entity_id=ci.id, before={"status": "draft"}, after={"status": "issued"})
    return _consolidated_out(db, ctx, ci)


def void_consolidated(db: Session, ctx: CurrentUser, consolidated_id: int, reason: str) -> dict:
    """Voiding releases its invoices so they can be consolidated again. The consolidated record stays."""
    ci = _get_consolidated(db, ctx, consolidated_id)
    if ci.status == "void":
        raise _err(status.HTTP_409_CONFLICT, "CONSOLIDATED_ALREADY_VOID", "This consolidated invoice is already void.")
    items = db.scalars(select(ConsolidatedInvoiceItem).where(ConsolidatedInvoiceItem.consolidated_invoice_id == ci.id)).all()
    released = [i.invoice_id for i in items]
    for it in items:
        db.delete(it)
    ci.status = "void"
    ci.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(db, ctx, action="consolidated.void", entity_type="consolidated_invoice", entity_id=ci.id, before={"status": "issued"}, after={"status": "void", "released_invoice_ids": released}, reason=reason)
    out = _consolidated_out(db, ctx, ci)
    return out


def consolidated_detail(db: Session, ctx: CurrentUser, consolidated_id: int) -> dict:
    return _consolidated_out(db, ctx, _get_consolidated(db, ctx, consolidated_id))


def list_consolidated(db: Session, ctx: CurrentUser, account_id: int) -> list[dict]:
    _get_account(db, ctx, account_id)
    out = []
    for ci in db.scalars(select(ConsolidatedInvoice).where(ConsolidatedInvoice.corporate_account_id == account_id).order_by(ConsolidatedInvoice.id.desc())).all():
        d = _consolidated_out(db, ctx, ci)
        out.append({k: d[k] for k in ("id", "code", "status", "period_from", "period_to", "totals")})
    return out


def consolidated_csv(data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Consolidated invoice", receivable_service._csv_cell(data["code"])])
    w.writerow(["Corporate account", receivable_service._csv_cell(data["corporate_account"]["name"])])
    w.writerow(["Period", data["period_from"], data["period_to"], "Status", data["status"]])
    w.writerow(["Invoice", "Patient", "Patient code", "Invoice date", "Due date", "Total (Rs.)", "Credit (Rs.)", "Paid (Rs.)", "Balance (Rs.)"])
    for r in data["invoices"]:
        w.writerow([receivable_service._csv_cell(r["invoice_code"]), receivable_service._csv_cell(r["patient_name"]), receivable_service._csv_cell(r["patient_code"]), r["invoice_date"], r["due_date"], format_paise_plain(r["total_paise"]), format_paise_plain(r["credit_paise"]), format_paise_plain(r["paid_paise"]), format_paise_plain(r["balance_paise"])])
    t = data["totals"]
    w.writerow(["Totals (Rs.)", "", "", "", "", format_paise_plain(t["total_paise"]), format_paise_plain(t["credit_paise"]), format_paise_plain(t["paid_paise"]), format_paise_plain(t["balance_paise"])])
    return buf.getvalue()


# --------------------------------------------------------------------------- detail and statement


def account_detail(db: Session, ctx: CurrentUser, account_id: int) -> dict:
    acct = _get_account(db, ctx, account_id)
    invoices = []
    for inv in db.scalars(select(Invoice).where(Invoice.corporate_account_id == acct.id, Invoice.branch_id == ctx.branch_id).order_by(Invoice.id.desc())).all():
        total, paid, bal, credit, waived = db.execute(
            text("SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}
        ).one()
        patient = db.get(Patient, inv.patient_id)
        invoices.append(
            {
                "id": inv.id, "code": inv.code, "status": inv.status, "patient_name": patient.full_name if patient else None,
                "patient_code": patient.code if patient else None, "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "total_paise": total, "credit_paise": credit, "waived_paise": waived, "paid_paise": paid, "balance_paise": bal,
            }
        )
    payments = [
        collections_service._payment_out(db, ctx, p, detail=False)
        for p in db.scalars(select(Payment).where(Payment.corporate_account_id == acct.id, Payment.branch_id == ctx.branch_id).order_by(Payment.id.desc())).all()
    ]
    patients = [
        {"id": p.id, "code": p.code, "full_name": p.full_name}
        for p in db.scalars(select(Patient).where(Patient.corporate_account_id == acct.id).order_by(Patient.full_name)).all()
    ]
    ageing = receivable_service.receivables(db, ctx, corporate_account_id=acct.id)
    return {
        "account": _account_out(db, acct),
        "invoices": invoices,
        "payments": payments,
        "patients": patients,
        "consolidated": list_consolidated(db, ctx, acct.id),
        "ageing": {"buckets": ageing["buckets"], "total_outstanding_paise": ageing["total_outstanding_paise"], "rows": ageing["rows"]},
    }


def statement(db: Session, ctx: CurrentUser, account_id: int, date_from: date, date_to: date) -> dict:
    """Corporate ledger statement. Closing balance equals v_corporate_balance.outstanding for a range ending today or later."""
    acct = _get_account(db, ctx, account_id)
    if date_to < date_from:
        raise FieldValidationError({"date_to": "The end date cannot be before the start date."})
    events: list[tuple[date, int, int, str, str, str, int]] = []
    n = 0

    def add(day: date, kind: str, ref: str, desc: str, delta: int) -> None:
        nonlocal n
        n += 1
        events.append((day, _ORDER[kind], n, kind, ref, desc, delta))

    inv_ids = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.corporate_account_id == acct.id, Invoice.branch_id == ctx.branch_id)).all()}
    for inv in inv_ids.values():
        if inv.issued_at is None:
            continue
        total = int(db.execute(text("SELECT total_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}).scalar() or 0)
        add(_local(ctx, inv.issued_at), "invoice", inv.code, f"Invoice {inv.code}", total)
        if inv.status == "void" and inv.voided_at is not None:
            add(_local(ctx, inv.voided_at), "invoice_void", inv.code, f"Invoice {inv.code} voided", -total)
    if inv_ids:
        for cn in db.scalars(select(CreditNote).where(CreditNote.invoice_id.in_(inv_ids), CreditNote.status == "issued")).all():
            add(_local(ctx, cn.issued_at), "credit_note", cn.code, f"Credit note {cn.code}", -cn.amount_paise)
        for w in db.scalars(select(InvoiceWaiver).where(InvoiceWaiver.invoice_id.in_(inv_ids))).all():
            add(_local(ctx, w.waived_at), "waiver", w.code, f"Waiver {w.code}", -w.amount_paise)
        for r in db.scalars(select(Refund).where(Refund.invoice_id.in_(inv_ids), Refund.payment_id.is_(None))).all():
            add(_local(ctx, r.refunded_at), "refund", r.code, f"Refund {r.code}", r.amount_paise)
    for p in db.scalars(select(Payment).where(Payment.corporate_account_id == acct.id, Payment.branch_id == ctx.branch_id)).all():
        add(p.business_date, "payment", p.code, f"Payment received by {p.method_value}", -p.amount_paise)
        if p.status == "reversed" and p.reversed_at is not None:
            add(_local(ctx, p.reversed_at), "payment_reversed", p.code, f"Receipt {p.code} reversed", p.amount_paise)
    events.sort()
    opening = sum(e[6] for e in events if e[0] < date_from)
    running = opening
    rows = []
    for day, _o, _n, kind, ref, desc, delta in events:
        if day < date_from or day > date_to:
            continue
        running += delta
        rows.append(
            {"date": day.isoformat(), "type": kind, "type_label": _LABELS[kind], "reference": ref, "description": desc,
             "debit_paise": delta if delta > 0 else 0, "credit_paise": -delta if delta < 0 else 0, "balance_paise": running}
        )
    from app.core.settings_registry import get_setting
    from app.models.foundation import Branch

    branch = db.get(Branch, ctx.branch_id)
    return {
        "account": {"id": acct.id, "code": acct.code, "name": acct.name},
        "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "opening_paise": opening, "rows": rows, "closing_paise": running,
        "current": corporate_balance(db, acct.id),
        "centre": {"name": branch.name if branch else "", "letterhead_lines": get_setting(db, ctx.branch_id, "print_letterhead_lines"), "footer": get_setting(db, ctx.branch_id, "print_receipt_footer")},
        "generated_on": _today(ctx).isoformat(),
    }


def statement_csv(data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Corporate statement", receivable_service._csv_cell(f"{data['account']['name']} ({data['account']['code']})")])
    w.writerow(["From", data["date_from"], "To", data["date_to"]])
    w.writerow(["Opening balance (Rs.)", format_paise_plain(data["opening_paise"])])
    w.writerow(["Date", "Type", "Reference", "Description", "Debit (Rs.)", "Credit (Rs.)", "Balance (Rs.)"])
    for r in data["rows"]:
        w.writerow([r["date"], r["type_label"], receivable_service._csv_cell(r["reference"]), receivable_service._csv_cell(r["description"]), format_paise_plain(r["debit_paise"]), format_paise_plain(r["credit_paise"]), format_paise_plain(r["balance_paise"])])
    w.writerow(["Closing balance (Rs.)", format_paise_plain(data["closing_paise"])])
    return buf.getvalue()


def record_consolidated_payment(db: Session, ctx: CurrentUser, consolidated_id: int, payload) -> dict:
    """Pay a consolidated invoice: the amount is allocated oldest invoice first, never above any invoice balance."""
    ci = _get_consolidated(db, ctx, consolidated_id)
    if ci.status != "issued":
        raise _err(status.HTTP_409_CONFLICT, "CONSOLIDATED_NOT_ISSUED", "Issue the consolidated invoice before recording a payment.")
    remaining = payload.amount_paise()
    allocations = []
    for inv in db.scalars(
        select(Invoice).join(ConsolidatedInvoiceItem, ConsolidatedInvoiceItem.invoice_id == Invoice.id)
        .where(ConsolidatedInvoiceItem.consolidated_invoice_id == ci.id).order_by(Invoice.id)
    ).all():
        if remaining <= 0:
            break
        bal = collections_service._invoice_row(db, inv.id)["balance_paise"]
        part = min(bal, remaining)
        if part > 0:
            allocations.append({"invoice_id": inv.id, "amount_rupees": f"{part // 100}.{part % 100:02d}"})
            remaining -= part
    if remaining > 0:
        raise _err(status.HTTP_409_CONFLICT, "ALLOCATION_EXCEEDS_BALANCE", "The amount is more than the balance due on this consolidated invoice.")
    body = CorporatePaymentRequest(
        amount_rupees=payload.amount_rupees, method_value=payload.method_value, reference=payload.reference,
        business_date=payload.business_date, allocations=allocations,
    )
    return record_corporate_payment(db, ctx, ci.corporate_account_id, body)
