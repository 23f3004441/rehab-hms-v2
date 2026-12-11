"""Billing B-2: patient account screen data and statement (screen, print and CSV share these functions)."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.money import format_paise_plain
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError
from app.models.billing import CreditApplication, CreditNote, Invoice, InvoiceWaiver, Payment, Refund, RefundRequest
from app.models.patients import Patient
from app.services import billing_interface, billing_service

# Event order inside one day: invoices first, then adjustments, then cash movements.
_ORDER = {"invoice": 0, "invoice_void": 1, "credit_note": 2, "waiver": 3, "payment": 4, "payment_reversed": 5, "refund": 6, "advance_applied": 7}
_LABELS = {
    "invoice": "Invoice issued",
    "invoice_void": "Invoice voided",
    "credit_note": "Credit note",
    "waiver": "Waiver",
    "payment": "Payment received",
    "payment_reversed": "Payment reversed",
    "refund": "Refund paid",
    "advance_applied": "Advance applied",
}


@dataclass
class _Event:
    day: date
    kind: str
    ref: str
    description: str
    delta_paise: int  # positive: patient owes more; negative: patient owes less
    seq: int


def _local_date(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _patient(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    return patient


def _events(db: Session, ctx: CurrentUser, patient_id: int) -> list[_Event]:
    ev: list[_Event] = []
    n = 0

    def add(day: date, kind: str, ref: str, desc: str, delta: int) -> None:
        nonlocal n
        n += 1
        ev.append(_Event(day, kind, ref, desc, delta, n))

    totals = {
        r[0]: r[1]
        for r in db.execute(
            text("SELECT i.id, vib.total_paise FROM invoice i JOIN v_invoice_balance vib ON vib.invoice_id = i.id WHERE i.patient_id = :p"),
            {"p": patient_id},
        ).all()
    }
    for inv in db.scalars(select(Invoice).where(
            Invoice.patient_id == patient_id, Invoice.branch_id == ctx.branch_id, Invoice.issued_at.is_not(None), Invoice.corporate_account_id.is_(None)
        )).all():
        add(_local_date(ctx, inv.issued_at), "invoice", inv.code, f"Invoice {inv.code}", totals[inv.id])
        if inv.status == "void" and inv.voided_at is not None:
            add(_local_date(ctx, inv.voided_at), "invoice_void", inv.code, f"Invoice {inv.code} voided", -totals[inv.id])
    for n_ in db.scalars(select(CreditNote).join(Invoice, Invoice.id == CreditNote.invoice_id).where(
            CreditNote.patient_id == patient_id, CreditNote.status == "issued", Invoice.corporate_account_id.is_(None)
        )).all():
        add(_local_date(ctx, n_.issued_at), "credit_note", n_.code, f"Credit note {n_.code}", -n_.amount_paise)
    for w in db.scalars(select(InvoiceWaiver).join(Invoice, Invoice.id == InvoiceWaiver.invoice_id).where(
            InvoiceWaiver.patient_id == patient_id, Invoice.corporate_account_id.is_(None)
        )
    ).all():
        add(_local_date(ctx, w.waived_at), "waiver", w.code, f"Waiver {w.code} ({w.reason_value})", -w.amount_paise)
    for p in db.scalars(select(Payment).where(Payment.patient_id == patient_id, Payment.branch_id == ctx.branch_id)).all():
        what = "Advance received" if p.kind == "advance_deposit" else "Payment received"
        add(p.business_date, "payment", p.code, f"{what} by {p.method_value}", -p.amount_paise)
        if p.status == "reversed" and p.reversed_at is not None:
            add(_local_date(ctx, p.reversed_at), "payment_reversed", p.code, f"Receipt {p.code} reversed", p.amount_paise)
    for r in db.scalars(select(Refund).where(Refund.patient_id == patient_id, Refund.branch_id == ctx.branch_id)).all():
        add(_local_date(ctx, r.refunded_at), "refund", r.code, f"Refund {r.code} by {r.method_value}", r.amount_paise)
    for a, code, inv_code in db.execute(
        select(CreditApplication, Payment.code, Invoice.code)
        .join(Payment, Payment.id == CreditApplication.payment_id)
        .join(Invoice, Invoice.id == CreditApplication.invoice_id)
        .where(Payment.patient_id == patient_id, Payment.status == "valid")
    ).all():
        add(_local_date(ctx, a.at), "advance_applied", code, f"Advance {code} applied to {inv_code} ({a.amount_paise / 100:.2f} rupees)", 0)
    ev.sort(key=lambda e: (e.day, _ORDER[e.kind], e.seq))
    return ev


def statement(db: Session, ctx: CurrentUser, patient_id: int, date_from: date, date_to: date) -> dict:
    """Ledger statement: opening balance, rows (debit raises what is owed, credit lowers it), closing balance.

    Closing balance (when the range ends today or later) equals dues minus advance held, both read from the views.
    """
    patient = _patient(db, patient_id)
    if date_to < date_from:
        raise FieldValidationError({"date_to": "The end date cannot be before the start date."})
    if (date_to - date_from).days > 1830:
        raise FieldValidationError({"date_to": "Choose a range of at most 5 years."})
    events = _events(db, ctx, patient_id)
    opening = sum(e.delta_paise for e in events if e.day < date_from)
    running = opening
    rows = []
    for e in events:
        if e.day < date_from or e.day > date_to:
            continue
        running += e.delta_paise
        rows.append(
            {
                "date": e.day.isoformat(),
                "type": e.kind,
                "type_label": _LABELS[e.kind],
                "reference": e.ref,
                "description": e.description,
                "debit_paise": e.delta_paise if e.delta_paise > 0 else 0,
                "credit_paise": -e.delta_paise if e.delta_paise < 0 else 0,
                "balance_paise": running,
            }
        )
    acct = billing_interface.get_patient_account(db, patient_id)
    return {
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name},
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "opening_paise": opening,
        "rows": rows,
        "closing_paise": running,
        "total_debit_paise": sum(r["debit_paise"] for r in rows),
        "total_credit_paise": sum(r["credit_paise"] for r in rows),
        "current": {
            "dues_paise": acct.dues_paise,
            "advance_held_paise": acct.advance_held_paise,
            "net_paise": acct.dues_paise - acct.advance_held_paise,
        },
        "centre": _centre(db, ctx),
        "generated_on": config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date().isoformat(),
    }


def _centre(db: Session, ctx: CurrentUser) -> dict:
    from app.core.settings_registry import get_setting
    from app.models.foundation import Branch

    branch = db.get(Branch, ctx.branch_id)
    return {
        "name": branch.name if branch else "",
        "letterhead_lines": get_setting(db, ctx.branch_id, "print_letterhead_lines"),
        "footer": get_setting(db, ctx.branch_id, "print_receipt_footer"),
    }


def _csv_cell(value: object) -> str:
    text_value = str(value)
    if text_value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text_value
    return text_value


def statement_csv(data: dict) -> str:
    """CSV of the exact statement data shown on screen. Cells that could run as formulas are neutralised."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Statement", _csv_cell(f"{data['patient']['full_name']} ({data['patient']['code']})")])
    w.writerow(["From", data["date_from"], "To", data["date_to"]])
    w.writerow(["Opening balance (Rs.)", format_paise_plain(data["opening_paise"])])
    w.writerow(["Date", "Type", "Reference", "Description", "Debit (Rs.)", "Credit (Rs.)", "Balance (Rs.)"])
    for r in data["rows"]:
        w.writerow(
            [
                r["date"],
                r["type_label"],
                _csv_cell(r["reference"]),
                _csv_cell(r["description"]),
                format_paise_plain(r["debit_paise"]),
                format_paise_plain(r["credit_paise"]),
                format_paise_plain(r["balance_paise"]),
            ]
        )
    w.writerow(["Closing balance (Rs.)", format_paise_plain(data["closing_paise"])])
    return buf.getvalue()


def patient_account(db: Session, ctx: CurrentUser, patient_id: int) -> dict:
    """Account screen data: every figure comes from the views or from the posted rows themselves."""
    summary = billing_service.patient_billing_account(db, ctx, patient_id)
    invoices = []
    for inv in db.scalars(select(Invoice).where(Invoice.patient_id == patient_id, Invoice.branch_id == ctx.branch_id).order_by(Invoice.id.desc())).all():
        t, paid, bal, credit, waived = db.execute(
            text("SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"),
            {"i": inv.id},
        ).one()
        invoices.append(
            {
                "id": inv.id, "code": inv.code, "status": inv.status,
                "invoice_date": _local_date(ctx, inv.issued_at or inv.created_at).isoformat(),
                "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "total_paise": t, "paid_paise": paid, "credit_paise": credit, "waived_paise": waived, "balance_paise": bal,
            }
        )
    payments = []
    for p in db.scalars(select(Payment).where(Payment.patient_id == patient_id, Payment.branch_id == ctx.branch_id).order_by(Payment.id.desc())).all():
        unalloc = db.execute(text("SELECT unallocated_paise FROM v_payment_unallocated WHERE payment_id = :p"), {"p": p.id}).scalar()
        payments.append(
            {
                "id": p.id, "receipt_number": p.code, "kind": p.kind, "status": p.status, "method_value": p.method_value,
                "business_date": p.business_date.isoformat(), "amount_paise": p.amount_paise, "unallocated_paise": int(unalloc or 0),
            }
        )
    notes = [
        {"id": n.id, "code": n.code, "invoice_id": n.invoice_id, "amount_paise": n.amount_paise, "kind": n.kind, "status": n.status}
        for n in db.scalars(select(CreditNote).where(CreditNote.patient_id == patient_id).order_by(CreditNote.id.desc())).all()
    ]
    waivers = [
        {"code": w.code, "invoice_id": w.invoice_id, "amount_paise": w.amount_paise, "reason_value": w.reason_value}
        for w in db.scalars(select(InvoiceWaiver).where(InvoiceWaiver.patient_id == patient_id).order_by(InvoiceWaiver.id.desc())).all()
    ]
    refunds = [
        {"id": r.id, "code": r.code, "status": r.status, "amount_paise": r.amount_paise, "method_value": r.method_value}
        for r in db.scalars(select(RefundRequest).where(RefundRequest.patient_id == patient_id).order_by(RefundRequest.id.desc())).all()
    ]
    return {
        **summary,
        "net_paise": summary["dues_paise"] - summary["advance_held_paise"],
        "invoices": invoices,
        "payments": payments,
        "credit_notes": notes,
        "waivers": waivers,
        "refunds": refunds,
    }
