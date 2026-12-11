"""Billing B-3: receivables with ageing buckets, follow-ups and CSV export. Figures come from the canonical views."""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.money import format_paise_plain
from app.core.permissions import CurrentUser
from app.core.scope import visible_entity_filter
from app.core.validation import FieldValidationError, escape_like
from app.models.billing import CorporateAccount, Invoice, InvoiceLine, ReceivableFollowup
from app.models.foundation import Department, Staff
from app.models.patients import Patient
from app.schemas.corporate import FollowupCreateRequest

BUCKETS = ("0-30", "31-60", "61-90", "90+")


def bucket_for(days_past_due: int) -> str:
    """Ageing bucket from days past the due date. Not yet due and up to 30 days past due is the first bucket."""
    if days_past_due <= 30:
        return "0-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


def _today(ctx: CurrentUser) -> date:
    return config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _local(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _latest_followups(db: Session, invoice_ids: list[int]) -> dict[int, ReceivableFollowup]:
    if not invoice_ids:
        return {}
    out: dict[int, ReceivableFollowup] = {}
    for f in db.scalars(select(ReceivableFollowup).where(ReceivableFollowup.invoice_id.in_(invoice_ids)).order_by(ReceivableFollowup.id)).all():
        out[f.invoice_id] = f
    return out


def _followup_out(f: ReceivableFollowup | None, names: dict[int, str] | None = None) -> dict | None:
    if f is None:
        return None
    return {
        "id": f.id,
        "at": f.at.isoformat() if f.at else None,
        "channel": f.channel,
        "outcome": f.note,
        "status": f.status,
        "promised_on": f.promised_on.isoformat() if f.promised_on else None,
        "promised_paise": f.promised_paise,
        "next_followup_on": f.next_followup_on.isoformat() if f.next_followup_on else None,
        "by": (names or {}).get(f.by_staff_id),
    }


def receivable_rows(
    db: Session,
    ctx: CurrentUser,
    *,
    bucket: str | None = None,
    department_id: int | None = None,
    corporate_account_id: int | None = None,
    q: str | None = None,
    patient_id: int | None = None,
    billed_to: str | None = None,
) -> list[dict]:
    today = _today(ctx)
    stmt = (
        select(Invoice, Patient)
        .join(Patient, Patient.id == Invoice.patient_id)
        .where(Invoice.branch_id == ctx.branch_id, Invoice.status == "issued", visible_entity_filter("invoice", ctx))
    )
    if corporate_account_id is not None:
        stmt = stmt.where(Invoice.corporate_account_id == corporate_account_id)
    if billed_to == "patient":
        stmt = stmt.where(Invoice.corporate_account_id.is_(None))
    elif billed_to == "corporate":
        stmt = stmt.where(Invoice.corporate_account_id.is_not(None))
    if patient_id is not None:
        stmt = stmt.where(Invoice.patient_id == patient_id)
    if department_id is not None:
        stmt = stmt.where(Invoice.id.in_(select(InvoiceLine.invoice_id).where(InvoiceLine.department_id == department_id)))
    if q:
        like = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            Invoice.code.ilike(like, escape="\\")
            | Patient.full_name.ilike(like, escape="\\")
            | Patient.code.ilike(like, escape="\\")
            | Invoice.corporate_account_id.in_(select(CorporateAccount.id).where(CorporateAccount.name.ilike(like, escape="\\")))
        )
    pairs = db.execute(stmt.order_by(Invoice.due_date, Invoice.id)).all()
    ids = [inv.id for inv, _ in pairs]
    followups = _latest_followups(db, ids)
    corp_names = {c.id: c.name for c in db.scalars(select(CorporateAccount).where(CorporateAccount.branch_id == ctx.branch_id)).all()}
    rows: list[dict] = []
    for inv, pat in pairs:
        t, paid, bal, credit, waived = db.execute(
            text("SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"),
            {"i": inv.id},
        ).one()
        if bal <= 0:
            continue
        due = inv.due_date or _local(ctx, inv.issued_at or inv.created_at)
        days = max(0, (today - due).days)
        b = bucket_for(days)
        if bucket and b != bucket:
            continue
        rows.append(
            {
                "invoice_id": inv.id,
                "invoice_code": inv.code,
                "patient_id": pat.id,
                "patient_code": pat.code,
                "patient_name": pat.full_name,
                "corporate_account_id": inv.corporate_account_id,
                "corporate_name": corp_names.get(inv.corporate_account_id) if inv.corporate_account_id else None,
                "invoice_date": _local(ctx, inv.issued_at or inv.created_at).isoformat(),
                "due_date": due.isoformat(),
                "days_past_due": days,
                "bucket": b,
                "total_paise": t,
                "paid_paise": paid,
                "credit_paise": credit,
                "waived_paise": waived,
                "balance_paise": bal,
                "last_followup": _followup_out(followups.get(inv.id)),
            }
        )
    return rows


def receivables(db: Session, ctx: CurrentUser, **filters: Any) -> dict:
    """Outstanding invoices with ageing, plus totals by bucket, patient and corporate account (all computed here)."""
    rows = receivable_rows(db, ctx, **filters)
    by_bucket = {b: {"bucket": b, "count": 0, "balance_paise": 0} for b in BUCKETS}
    patients: dict[int, dict] = {}
    corporates: dict[int, dict] = {}
    for r in rows:
        bk = by_bucket[r["bucket"]]
        bk["count"] += 1
        bk["balance_paise"] += r["balance_paise"]
        if r["corporate_account_id"] is None:
            g = patients.setdefault(r["patient_id"], {"patient_id": r["patient_id"], "patient_code": r["patient_code"], "patient_name": r["patient_name"], "invoices": 0, "balance_paise": 0, "oldest_bucket": "0-30"})
        else:
            g = corporates.setdefault(r["corporate_account_id"], {"corporate_account_id": r["corporate_account_id"], "corporate_name": r["corporate_name"], "invoices": 0, "balance_paise": 0, "oldest_bucket": "0-30"})
        g["invoices"] += 1
        g["balance_paise"] += r["balance_paise"]
        if BUCKETS.index(r["bucket"]) > BUCKETS.index(g["oldest_bucket"]):
            g["oldest_bucket"] = r["bucket"]
    return {
        "as_of": _today(ctx).isoformat(),
        "rows": rows,
        "buckets": list(by_bucket.values()),
        "total_outstanding_paise": sum(r["balance_paise"] for r in rows),
        "invoice_count": len(rows),
        "by_patient": sorted(patients.values(), key=lambda g: -g["balance_paise"]),
        "by_corporate": sorted(corporates.values(), key=lambda g: -g["balance_paise"]),
    }


def _csv_cell(value: object) -> str:
    s = str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def receivables_csv(data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Receivables as of", data["as_of"]])
    w.writerow(["Invoice", "Patient", "Patient code", "Corporate account", "Invoice date", "Due date", "Days past due", "Ageing bucket", "Total (Rs.)", "Paid (Rs.)", "Balance (Rs.)"])
    for r in data["rows"]:
        w.writerow(
            [
                _csv_cell(r["invoice_code"]), _csv_cell(r["patient_name"]), _csv_cell(r["patient_code"]), _csv_cell(r["corporate_name"] or ""),
                r["invoice_date"], r["due_date"], r["days_past_due"], r["bucket"],
                format_paise_plain(r["total_paise"]), format_paise_plain(r["paid_paise"]), format_paise_plain(r["balance_paise"]),
            ]
        )
    w.writerow(["Total outstanding (Rs.)", format_paise_plain(data["total_outstanding_paise"])])
    return buf.getvalue()


# --------------------------------------------------------------------------- follow-ups


def create_followup(db: Session, ctx: CurrentUser, payload: FollowupCreateRequest) -> dict:
    inv = db.scalar(select(Invoice).where(Invoice.id == payload.invoice_id, Invoice.branch_id == ctx.branch_id))
    if inv is None or inv.status != "issued":
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Issued invoice not found.")
    balance = int(db.execute(text("SELECT balance_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}).scalar() or 0)
    today = _today(ctx)
    fields: dict[str, str] = {}
    if payload.status in ("open", "promised", "escalated") and balance <= 0:
        fields["status"] = "This invoice has nothing outstanding. Close the follow-up instead."
    if payload.promised_on is not None and payload.promised_on < today:
        fields["promised_on"] = "The promised date cannot be in the past."
    if payload.next_followup_on is not None and payload.next_followup_on < today:
        fields["next_followup_on"] = "The next follow-up date cannot be in the past."
    if payload.status == "promised" and payload.promised_paise() is not None and payload.promised_paise() > balance:
        fields["promised_rupees"] = "The promised amount cannot be more than the balance due."
    if fields:
        raise FieldValidationError(fields)
    row = ReceivableFollowup(
        invoice_id=inv.id,
        patient_id=inv.patient_id,
        at=config_mod.utc_now(),
        by_staff_id=ctx.staff_id,
        channel=payload.channel,
        note=payload.outcome,
        status=payload.status,
        next_followup_on=payload.next_followup_on,
        promised_on=payload.promised_on,
        promised_paise=payload.promised_paise(),
        created_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db, ctx, action="receivable.followup", entity_type="receivable_followup", entity_id=row.id,
        after={"invoice_id": inv.id, "channel": row.channel, "status": row.status, "promised_on": payload.promised_on.isoformat() if payload.promised_on else None, "promised_paise": row.promised_paise, "next_followup_on": payload.next_followup_on.isoformat() if payload.next_followup_on else None},
        patient_id=inv.patient_id, reason=payload.outcome,
    )
    return _followup_out(row, {ctx.staff_id: ctx.full_name})  # type: ignore[return-value]


def list_followups(db: Session, ctx: CurrentUser, invoice_id: int) -> list[dict]:
    inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.branch_id == ctx.branch_id, visible_entity_filter("invoice", ctx)))
    if inv is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    rows = db.scalars(select(ReceivableFollowup).where(ReceivableFollowup.invoice_id == inv.id).order_by(ReceivableFollowup.id.desc())).all()
    names = {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_({r.by_staff_id for r in rows}))).all()} if rows else {}
    return [_followup_out(r, names) for r in rows]  # type: ignore[misc]


def followup_worklists(db: Session, ctx: CurrentUser) -> dict:
    """Overdue follow-ups (next date passed) and promises due today, from each outstanding invoice's latest follow-up."""
    today = _today(ctx)
    rows = receivable_rows(db, ctx)
    overdue: list[dict] = []
    promised_today: list[dict] = []
    broken: list[dict] = []
    for r in rows:
        f = r["last_followup"]
        if f is None or f["status"] in ("paid", "closed"):
            continue
        if f["next_followup_on"] and f["next_followup_on"] < today.isoformat():
            overdue.append(r)
        if f["status"] == "promised" and f["promised_on"]:
            if f["promised_on"] == today.isoformat():
                promised_today.append(r)
            elif f["promised_on"] < today.isoformat():
                broken.append(r)
    return {"as_of": today.isoformat(), "overdue": overdue, "promised_today": promised_today, "broken_promises": broken}


def department_options(db: Session, ctx: CurrentUser) -> list[dict]:
    return [{"id": d.id, "name": d.name} for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id, Department.is_active.is_(True)).order_by(Department.name)).all()]
