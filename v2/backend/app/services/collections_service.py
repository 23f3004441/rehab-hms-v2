"""Billing B-2 service: payments, advances, reversals, receipts, waivers, refunds, registration fee, manual lines."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError, escape_like
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import (
    CreditApplication,
    CreditNote,
    DayClose,
    Invoice,
    InvoiceLine,
    InvoiceWaiver,
    Payment,
    PaymentAllocation,
    Refund,
    RefundRequest,
)
from app.models.enums import InvoiceStatus
from app.models.foundation import AuditLog, Department, RefItem, Staff
from app.models.patients import Patient
from app.schemas.billing import BillItemIn, InvoiceCreateRequest, InvoiceIssueRequest
from app.schemas.collections import (
    ApplyAdvanceRequest,
    ManualLineRequest,
    PaymentCreateRequest,
    PaymentReverseRequest,
    RefundDecisionRequest,
    RefundProcessRequest,
    RefundRequestCreate,
    RegistrationFeeRequest,
    WaiverRequest,
)
from app.services import billing_interface, billing_service
from app.services.billing_service import resolve_approver

BACKDATE_LIMIT_DAYS = 30
REFUND_APPROVAL_KEYS = ("approve.refund", "approve.payment_reversal")


def _err(code_status: int, code: str, message: str, **extra: Any) -> AppError:
    return AppError(code_status, code, message, extra=extra or None)


def _today(ctx: CurrentUser) -> date:
    return config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _local_date(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _patient(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    return patient


def _staff_names(db: Session, ids: set[int | None]) -> dict[int, str]:
    clean = {i for i in ids if i}
    if not clean:
        return {}
    return {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(clean))).all()}


def _invoice_row(db: Session, invoice_id: int) -> dict:
    row = db.execute(
        text(
            "SELECT total_paise, paid_paise, balance_paise, credit_paise, waived_paise "
            "FROM v_invoice_balance WHERE invoice_id = :i"
        ),
        {"i": invoice_id},
    ).one()
    return {"total_paise": row[0], "paid_paise": row[1], "balance_paise": row[2], "credit_paise": row[3], "waived_paise": row[4]}


def _unallocated(db: Session, payment_id: int) -> int:
    value = db.execute(
        text("SELECT unallocated_paise FROM v_payment_unallocated WHERE payment_id = :p"), {"p": payment_id}
    ).scalar()
    return int(value or 0)


def _method_ok(db: Session, method_value: str) -> None:
    ok = db.scalar(
        select(RefItem.id).where(
            RefItem.list_key == "payment_method", RefItem.value == method_value, RefItem.is_active.is_(True)
        )
    )
    if ok is None:
        raise FieldValidationError({"method_value": "Pick a payment mode from the list."})


def _needs_reference(method_value: str) -> bool:
    return method_value.strip().lower() != "cash"


def _assert_open_date(db: Session, ctx: CurrentUser, business_date: date, what: str = "Payments") -> None:
    closed = db.scalar(
        select(DayClose.id).where(
            DayClose.branch_id == ctx.branch_id, DayClose.business_date == business_date, DayClose.status == "closed"
        )
    )
    if closed is not None:
        raise _err(
            status.HTTP_409_CONFLICT,
            "BUSINESS_DATE_CLOSED",
            f"The business day {business_date.isoformat()} is already closed. {what} cannot be recorded for it.",
        )


# --------------------------------------------------------------------------- payments


def _payment_out(db: Session, ctx: CurrentUser, p: Payment, *, detail: bool = True) -> dict:
    patient = db.get(Patient, p.patient_id) if p.patient_id else None
    out: dict = {
        "id": p.id,
        "receipt_number": p.code,
        "kind": p.kind,
        "status": p.status,
        "method_value": p.method_value,
        "reference": p.reference,
        "amount_paise": p.amount_paise,
        "business_date": p.business_date.isoformat(),
        "received_at": p.received_at.isoformat() if p.received_at else None,
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name} if patient else None,
        "unallocated_paise": _unallocated(db, p.id),
    }
    if not detail:
        return out
    allocs = db.execute(
        select(PaymentAllocation.invoice_id, PaymentAllocation.amount_paise, Invoice.code)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.payment_id == p.id)
        .order_by(PaymentAllocation.id)
    ).all()
    apps = db.execute(
        select(CreditApplication.invoice_id, CreditApplication.amount_paise, Invoice.code, CreditApplication.at)
        .join(Invoice, Invoice.id == CreditApplication.invoice_id)
        .where(CreditApplication.payment_id == p.id)
        .order_by(CreditApplication.id)
    ).all()
    names = _staff_names(db, {p.received_by_staff_id, p.reversed_by_staff_id})
    out.update(
        {
            "allocations": [{"invoice_id": i, "invoice_code": c, "amount_paise": a} for i, a, c in allocs],
            "applications": [
                {"invoice_id": i, "invoice_code": c, "amount_paise": a, "at": at.isoformat() if at else None} for i, a, c, at in apps
            ],
            "received_by": names.get(p.received_by_staff_id),
            "reversed_reason": p.reversed_reason,
            "reversed_at": p.reversed_at.isoformat() if p.reversed_at else None,
            "reversed_by": names.get(p.reversed_by_staff_id) if p.reversed_by_staff_id else None,
        }
    )
    return out


def _get_payment(db: Session, ctx: CurrentUser, payment_id: int) -> Payment:
    p = db.scalar(select(Payment).where(Payment.id == payment_id, Payment.branch_id == ctx.branch_id))
    if p is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Payment not found.")
    return p


def record_payment(db: Session, ctx: CurrentUser, payload: PaymentCreateRequest) -> dict:
    patient = _patient(db, payload.patient_id)
    amount = payload.amount_paise()
    _method_ok(db, payload.method_value)
    if _needs_reference(payload.method_value) and not payload.reference:
        raise FieldValidationError({"reference": "Enter the transaction, cheque or card reference."})
    today = _today(ctx)
    bdate = payload.business_date or today
    if bdate > today:
        raise FieldValidationError({"business_date": "The payment date cannot be in the future."})
    if bdate < today - timedelta(days=BACKDATE_LIMIT_DAYS):
        raise FieldValidationError({"business_date": f"The payment date cannot be more than {BACKDATE_LIMIT_DAYS} days back."})
    _assert_open_date(db, ctx, bdate)

    allocations: list[tuple[Invoice, int]] = []
    if payload.kind == "advance_deposit":
        if payload.allocations:
            raise FieldValidationError({"allocations": "An advance is not allocated to invoices. Apply it to an invoice afterwards."})
    else:
        if not payload.allocations:
            raise FieldValidationError({"allocations": "Choose the invoice(s) this payment is for, or record it as an advance."})
        seen: set[int] = set()
        total = 0
        for idx, alloc in enumerate(payload.allocations):
            if alloc.invoice_id in seen:
                raise FieldValidationError({f"allocations.{idx}.invoice_id": "The same invoice is listed twice."})
            seen.add(alloc.invoice_id)
            inv = db.scalar(select(Invoice).where(Invoice.id == alloc.invoice_id, Invoice.branch_id == ctx.branch_id))
            if inv is None or inv.patient_id != patient.id:
                raise FieldValidationError({f"allocations.{idx}.invoice_id": "That invoice does not belong to this patient."})
            if inv.status != InvoiceStatus.ISSUED.value:
                raise FieldValidationError({f"allocations.{idx}.invoice_id": "Only issued invoices can receive a payment."})
            if inv.corporate_account_id is not None:
                raise FieldValidationError({f"allocations.{idx}.invoice_id": "This invoice is billed to a corporate account. Record the payment on the corporate account."})
            part = alloc.amount_paise()
            balance = _invoice_row(db, inv.id)["balance_paise"]
            if part > balance:
                raise _err(
                    status.HTTP_409_CONFLICT,
                    "ALLOCATION_EXCEEDS_BALANCE",
                    f"{inv.code} has only {balance / 100:.2f} rupees due. A payment cannot be allocated above the balance.",
                    invoice_id=inv.id,
                )
            allocations.append((inv, part))
            total += part
        if total != amount:
            raise FieldValidationError(
                {"amount_rupees": "The amount must equal the total allocated to invoices. Record any extra as an advance."}
            )

    payment = Payment(
        code=next_code(db, CODE_PREFIXES["payment"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        business_date=bdate,
        received_at=config_mod.utc_now(),
        amount_paise=amount,
        method_value=payload.method_value,
        reference=payload.reference,
        kind=payload.kind,
        status="valid",
        received_by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(payment)
    db.flush()
    for inv, part in allocations:
        db.add(PaymentAllocation(payment_id=payment.id, invoice_id=inv.id, amount_paise=part, created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id))
    db.flush()
    write_audit(
        db, ctx, action="payment.record", entity_type="payment", entity_id=payment.id,
        after={
            "receipt_number": payment.code, "kind": payment.kind, "amount_paise": amount, "method_value": payment.method_value,
            "reference": payment.reference, "business_date": bdate.isoformat(),
            "allocations": [{"invoice_id": i.id, "amount_paise": a} for i, a in allocations],
        },
        patient_id=patient.id,
    )
    return _payment_out(db, ctx, payment)


def apply_advance(db: Session, ctx: CurrentUser, invoice_id: int, payload: ApplyAdvanceRequest) -> dict:
    inv = billing_service._get_invoice(db, ctx, invoice_id)
    if inv.status != InvoiceStatus.ISSUED.value:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_NOT_ISSUED", "Advance can only be applied to an issued invoice.")
    if inv.corporate_account_id is not None:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_BILLED_TO_CORPORATE", "This invoice is billed to a corporate account. A patient's advance cannot pay it.")
    pay = _get_payment(db, ctx, payload.payment_id)
    if pay.kind != "advance_deposit" or pay.status != "valid" or pay.patient_id != inv.patient_id:
        raise FieldValidationError({"payment_id": "Choose a valid advance held for this patient."})
    amount = payload.amount_paise()
    held = _unallocated(db, pay.id)
    if amount > held:
        raise _err(status.HTTP_409_CONFLICT, "ADVANCE_EXCEEDS_HELD", "That advance does not have enough left to apply.")
    before = _invoice_row(db, inv.id)
    if amount > before["balance_paise"]:
        raise _err(status.HTTP_409_CONFLICT, "ALLOCATION_EXCEEDS_BALANCE", "The amount is more than the invoice balance.")
    app = CreditApplication(payment_id=pay.id, invoice_id=inv.id, amount_paise=amount, by_staff_id=ctx.staff_id, created_by_staff_id=ctx.staff_id)
    db.add(app)
    db.flush()
    write_audit(
        db, ctx, action="advance.apply", entity_type="credit_application", entity_id=app.id,
        before={"invoice_balance_paise": before["balance_paise"], "advance_left_paise": held},
        after={"invoice_balance_paise": _invoice_row(db, inv.id)["balance_paise"], "advance_left_paise": _unallocated(db, pay.id), "amount_paise": amount, "receipt_number": pay.code},
        patient_id=inv.patient_id,
    )
    return billing_service.get_invoice_detail(db, ctx, inv.id)


def reverse_payment(db: Session, ctx: CurrentUser, payment_id: int, payload: PaymentReverseRequest) -> dict:
    pay = _get_payment(db, ctx, payment_id)
    if pay.status == "reversed":
        raise _err(status.HTTP_409_CONFLICT, "PAYMENT_ALREADY_REVERSED", "This payment is already reversed.")
    approver_id = resolve_approver(db, ctx, "approve.payment_reversal", payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "PAYMENT_REVERSAL_APPROVAL_REQUIRED", "Reversing a payment needs an approver.")
    refunded = db.scalar(select(func.count()).select_from(Refund).where(Refund.payment_id == pay.id))
    pending = db.scalar(
        select(func.count()).select_from(RefundRequest).where(
            RefundRequest.payment_id == pay.id, RefundRequest.status.in_(("requested", "approved"))
        )
    )
    if refunded or pending:
        raise _err(status.HTTP_409_CONFLICT, "PAYMENT_HAS_REFUND", "This payment has a refund in progress or processed, so it cannot be reversed.")
    affected = [
        r[0]
        for r in db.execute(
            text(
                "SELECT invoice_id FROM payment_allocation WHERE payment_id = :p "
                "UNION SELECT invoice_id FROM credit_application WHERE payment_id = :p"
            ),
            {"p": pay.id},
        ).all()
    ]
    before = {"status": pay.status, "invoice_balances": {i: _invoice_row(db, i)["balance_paise"] for i in affected}}
    pay.status = "reversed"
    pay.reversed_reason = payload.reason
    pay.reversed_at = config_mod.utc_now()
    pay.reversed_by_staff_id = approver_id
    pay.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="payment.reverse", entity_type="payment", entity_id=pay.id, before=before,
        after={
            "status": pay.status, "receipt_number": pay.code, "approved_by_staff_id": approver_id,
            "invoice_balances": {i: _invoice_row(db, i)["balance_paise"] for i in affected},
        },
        patient_id=pay.patient_id, reason=payload.reason,
    )
    return _payment_out(db, ctx, pay)


def get_payment_detail(db: Session, ctx: CurrentUser, payment_id: int) -> dict:
    return _payment_out(db, ctx, _get_payment(db, ctx, payment_id))


def list_payments(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None,
    status_filter: str | None,
    method: str | None,
    patient_id: int | None,
    kind: str | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> dict:
    stmt = select(Payment).outerjoin(Patient, Patient.id == Payment.patient_id).where(Payment.branch_id == ctx.branch_id)
    if status_filter:
        stmt = stmt.where(Payment.status == status_filter)
    if method:
        stmt = stmt.where(Payment.method_value == method)
    if patient_id:
        stmt = stmt.where(Payment.patient_id == patient_id)
    if kind:
        stmt = stmt.where(Payment.kind == kind)
    if date_from:
        stmt = stmt.where(Payment.business_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.business_date <= date_to)
    if q:
        like = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(Payment.code.ilike(like, escape="\\"), Patient.full_name.ilike(like, escape="\\"), Patient.code.ilike(like, escape="\\"))
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Payment.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_payment_out(db, ctx, p, detail=False) for p in rows], "total": int(total or 0), "page": page, "page_size": page_size}


# --------------------------------------------------------------------------- receipts


def _print_count(db: Session, entity_type: str, entity_id: int) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(AuditLog).where(
                AuditLog.entity_type == entity_type,
                AuditLog.entity_id == entity_id,
                AuditLog.action.in_(("receipt.print", "receipt.reprint")),
            )
        )
        or 0
    )


def _centre(db: Session, ctx: CurrentUser) -> dict:
    from app.models.foundation import Branch

    branch = db.get(Branch, ctx.branch_id)
    return {
        "name": branch.name if branch else "",
        "letterhead_lines": get_setting(db, ctx.branch_id, "print_letterhead_lines"),
        "footer": get_setting(db, ctx.branch_id, "print_receipt_footer"),
    }


def get_receipt(db: Session, ctx: CurrentUser, payment_id: int) -> dict:
    """Receipt data. A cancelled receipt belongs to a reversed payment. The second and later prints are duplicates."""
    pay = _get_payment(db, ctx, payment_id)
    out = _payment_out(db, ctx, pay)
    count = _print_count(db, "payment", pay.id)
    out.update(
        {
            "document": "receipt",
            "cancelled": pay.status == "reversed",
            "print_count": count,
            "is_duplicate": count >= 1,
            "centre": _centre(db, ctx),
        }
    )
    return out


def mark_receipt_printed(db: Session, ctx: CurrentUser, payment_id: int) -> dict:
    pay = _get_payment(db, ctx, payment_id)
    count = _print_count(db, "payment", pay.id)
    write_audit(
        db, ctx, action="receipt.print" if count == 0 else "receipt.reprint", entity_type="payment", entity_id=pay.id,
        after={"receipt_number": pay.code, "print_number": count + 1, "duplicate": count >= 1}, patient_id=pay.patient_id,
    )
    db.flush()
    return get_receipt(db, ctx, pay.id)


# --------------------------------------------------------------------------- waivers


def waive_invoice(db: Session, ctx: CurrentUser, invoice_id: int, payload: WaiverRequest) -> dict:
    approver_id = resolve_approver(db, ctx, "approve.waive_dues", payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "WAIVER_APPROVAL_REQUIRED", "A waiver needs an approver.")
    inv = billing_service._get_invoice(db, ctx, invoice_id)
    return _waive(db, ctx, inv, payload.amount_paise(), payload.reason_value, payload.note, approver_id)


def _waive(db: Session, ctx: CurrentUser, inv: Invoice, amount: int, reason_value: str, note: str | None, approver_id: int) -> dict:
    if inv.status != InvoiceStatus.ISSUED.value:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_NOT_ISSUED", "A waiver can only be recorded on an issued invoice.")
    ok = db.scalar(select(RefItem.id).where(RefItem.list_key == "discount_reason", RefItem.value == reason_value, RefItem.is_active.is_(True)))
    if ok is None:
        raise FieldValidationError({"reason_value": "Pick a reason from the list."})
    before = _invoice_row(db, inv.id)
    if amount > before["balance_paise"]:
        raise FieldValidationError({"amount_rupees": "The waiver cannot be more than the balance due."})
    row = InvoiceWaiver(
        code=next_code(db, CODE_PREFIXES["invoice_waiver"]),
        branch_id=ctx.branch_id,
        invoice_id=inv.id,
        patient_id=inv.patient_id,
        amount_paise=amount,
        reason_value=reason_value,
        note=note,
        approved_by_staff_id=approver_id,
        waived_at=config_mod.utc_now(),
        created_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db, ctx, action="invoice.waive", entity_type="invoice_waiver", entity_id=row.id, before=before,
        after={**_invoice_row(db, inv.id), "waiver_code": row.code, "amount_paise": amount, "reason_value": reason_value, "approved_by_staff_id": approver_id},
        patient_id=inv.patient_id, reason=note or reason_value,
    )
    return billing_service.get_invoice_detail(db, ctx, inv.id)


# --------------------------------------------------------------------------- refunds


def _policy(db: Session, ctx: CurrentUser) -> tuple[str, int]:
    pol = get_setting(db, ctx.branch_id, "refund_policy")
    mode = pol["mode"]
    percent = 100 if mode == "full" else (0 if mode == "none" else int(pol["partial_percent"]))
    return mode, percent


def _pending_total(db: Session, *, payment_id: int | None, credit_note_id: int | None, invoice_id: int | None, exclude_id: int | None) -> int:
    stmt = select(func.coalesce(func.sum(RefundRequest.amount_paise), 0)).where(RefundRequest.status.in_(("requested", "approved")))
    if payment_id is not None:
        stmt = stmt.where(RefundRequest.payment_id == payment_id)
    elif invoice_id is not None:
        stmt = stmt.join(CreditNote, CreditNote.id == RefundRequest.credit_note_id).where(CreditNote.invoice_id == invoice_id)
    if exclude_id is not None:
        stmt = stmt.where(RefundRequest.id != exclude_id)
    return int(db.scalar(stmt) or 0)


def refundable_for_payment(db: Session, ctx: CurrentUser, pay: Payment, *, exclude_id: int | None = None) -> int:
    if pay.status != "valid":
        return 0
    _mode, percent = _policy(db, ctx)
    processed = int(db.scalar(select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(Refund.payment_id == pay.id)) or 0)
    pending = _pending_total(db, payment_id=pay.id, credit_note_id=None, invoice_id=None, exclude_id=exclude_id)
    by_policy = pay.amount_paise * percent // 100 - processed - pending
    by_money = _unallocated(db, pay.id) - pending
    return max(0, min(by_policy, by_money))


def refundable_for_credit_note(db: Session, note: CreditNote, *, exclude_id: int | None = None) -> int:
    if note.status != "issued":
        return 0
    row = _invoice_row(db, note.invoice_id)
    excess = max(0, row["paid_paise"] - (row["total_paise"] - row["credit_paise"] - row["waived_paise"]))
    used_stmt = select(func.coalesce(func.sum(RefundRequest.amount_paise), 0)).where(
        RefundRequest.credit_note_id == note.id, RefundRequest.status.in_(("requested", "approved", "processed"))
    )
    if exclude_id is not None:
        used_stmt = used_stmt.where(RefundRequest.id != exclude_id)
    used_for_note = int(db.scalar(used_stmt) or 0)
    pending_on_invoice = _pending_total(db, payment_id=None, credit_note_id=note.id, invoice_id=note.invoice_id, exclude_id=exclude_id)
    return max(0, min(note.amount_paise - used_for_note, excess - pending_on_invoice))


def _refund_out(db: Session, ctx: CurrentUser, rq: RefundRequest) -> dict:
    patient = db.get(Patient, rq.patient_id)
    names = _staff_names(db, {rq.requested_by_staff_id, rq.decided_by_staff_id, rq.processed_by_staff_id})
    pay = db.get(Payment, rq.payment_id) if rq.payment_id else None
    note = db.get(CreditNote, rq.credit_note_id) if rq.credit_note_id else None
    refund = db.get(Refund, rq.refund_id) if rq.refund_id else None
    return {
        "id": rq.id,
        "code": rq.code,
        "status": rq.status,
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name} if patient else None,
        "source_type": "payment" if pay else "credit_note",
        "source_id": pay.id if pay else (note.id if note else None),
        "source_code": pay.code if pay else (note.code if note else None),
        "amount_paise": rq.amount_paise,
        "reason": rq.reason,
        "method_value": rq.method_value,
        "requested_by": names.get(rq.requested_by_staff_id),
        "requested_at": rq.created_at.isoformat() if rq.created_at else None,
        "decided_by": names.get(rq.decided_by_staff_id) if rq.decided_by_staff_id else None,
        "decided_at": rq.decided_at.isoformat() if rq.decided_at else None,
        "reject_reason": rq.reject_reason,
        "processed_by": names.get(rq.processed_by_staff_id) if rq.processed_by_staff_id else None,
        "processed_at": rq.processed_at.isoformat() if rq.processed_at else None,
        "process_reference": rq.process_reference,
        "refund_code": refund.code if refund else None,
    }


def _get_refund_request(db: Session, ctx: CurrentUser, request_id: int) -> RefundRequest:
    rq = db.scalar(select(RefundRequest).where(RefundRequest.id == request_id, RefundRequest.branch_id == ctx.branch_id))
    if rq is None:
        raise _err(status.HTTP_404_NOT_FOUND, "REFUND_NOT_FOUND", "Refund request not found.")
    return rq


def request_refund(db: Session, ctx: CurrentUser, payload: RefundRequestCreate) -> dict:
    mode, _percent = _policy(db, ctx)
    if mode == "none":
        raise _err(status.HTTP_409_CONFLICT, "REFUND_NOT_ALLOWED", "The centre refund policy does not allow refunds.")
    _method_ok(db, payload.method_value)
    amount = payload.amount_paise()
    pay = note = None
    if payload.payment_id is not None:
        pay = _get_payment(db, ctx, payload.payment_id)
        patient_id = pay.patient_id
        limit = refundable_for_payment(db, ctx, pay)
    else:
        note = db.scalar(select(CreditNote).where(CreditNote.id == payload.credit_note_id, CreditNote.branch_id == ctx.branch_id))
        if note is None:
            raise _err(status.HTTP_404_NOT_FOUND, "CREDIT_NOTE_NOT_FOUND", "Credit note not found.")
        patient_id = note.patient_id
        limit = refundable_for_credit_note(db, note)
    if amount > limit:
        raise _err(
            status.HTTP_409_CONFLICT,
            "REFUND_EXCEEDS_REFUNDABLE",
            f"The refund cannot be more than the refundable amount ({limit / 100:.2f} rupees).",
            refundable_paise=limit,
        )
    auto = not bool(get_setting(db, ctx.branch_id, "refund_requires_approval"))
    now = config_mod.utc_now()
    rq = RefundRequest(
        code=next_code(db, CODE_PREFIXES["refund_request"]),
        branch_id=ctx.branch_id,
        patient_id=patient_id,
        payment_id=pay.id if pay else None,
        credit_note_id=note.id if note else None,
        amount_paise=amount,
        reason=payload.reason,
        method_value=payload.method_value,
        status="approved" if auto else "requested",
        requested_by_staff_id=ctx.staff_id,
        decided_by_staff_id=ctx.staff_id if auto else None,
        decided_at=now if auto else None,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(rq)
    db.flush()
    write_audit(
        db, ctx, action="refund.request", entity_type="refund_request", entity_id=rq.id,
        after={"code": rq.code, "status": rq.status, "amount_paise": amount, "source": "payment" if pay else "credit_note", "auto_approved": auto},
        patient_id=patient_id, reason=payload.reason,
    )
    return _refund_out(db, ctx, rq)


def decide_refund(db: Session, ctx: CurrentUser, request_id: int, payload: RefundDecisionRequest) -> dict:
    approver_id = resolve_approver(db, ctx, REFUND_APPROVAL_KEYS, payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "REFUND_APPROVAL_REQUIRED", "A refund needs an approver.")
    rq = _get_refund_request(db, ctx, request_id)
    if rq.status != "requested":
        raise _err(status.HTTP_409_CONFLICT, "REFUND_NOT_PENDING", "Only a requested refund can be approved or rejected.")
    before = {"status": rq.status}
    if payload.decision == "approve":
        limit = _current_limit(db, ctx, rq)
        if rq.amount_paise > limit:
            raise _err(status.HTTP_409_CONFLICT, "REFUND_EXCEEDS_REFUNDABLE", "The refund is now more than the refundable amount.", refundable_paise=limit)
        rq.status = "approved"
    else:
        rq.status = "rejected"
        rq.reject_reason = payload.reject_reason
    rq.decided_by_staff_id = approver_id
    rq.decided_at = config_mod.utc_now()
    rq.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action=f"refund.{payload.decision}", entity_type="refund_request", entity_id=rq.id, before=before,
        after={"status": rq.status, "approved_by_staff_id": approver_id}, patient_id=rq.patient_id, reason=rq.reject_reason or rq.reason,
    )
    return _refund_out(db, ctx, rq)


def _current_limit(db: Session, ctx: CurrentUser, rq: RefundRequest) -> int:
    if rq.payment_id is not None:
        return refundable_for_payment(db, ctx, db.get(Payment, rq.payment_id), exclude_id=rq.id)
    return refundable_for_credit_note(db, db.get(CreditNote, rq.credit_note_id), exclude_id=rq.id)


def process_refund(db: Session, ctx: CurrentUser, request_id: int, payload: RefundProcessRequest) -> dict:
    rq = _get_refund_request(db, ctx, request_id)
    if rq.status != "approved":
        raise _err(status.HTTP_409_CONFLICT, "REFUND_NOT_APPROVED", "Only an approved refund can be processed.")
    _method_ok(db, payload.method_value)
    _assert_open_date(db, ctx, _today(ctx), what="Refunds")
    if _needs_reference(payload.method_value) and not payload.reference:
        raise FieldValidationError({"reference": "Enter the transaction or cheque reference."})
    limit = _current_limit(db, ctx, rq)
    if rq.amount_paise > limit:
        raise _err(status.HTTP_409_CONFLICT, "REFUND_EXCEEDS_REFUNDABLE", "The refund is now more than the refundable amount.", refundable_paise=limit)
    mode, percent = _policy(db, ctx)
    note = db.get(CreditNote, rq.credit_note_id) if rq.credit_note_id else None
    now = config_mod.utc_now()
    refund = Refund(
        code=next_code(db, CODE_PREFIXES["refund"]),
        branch_id=ctx.branch_id,
        patient_id=rq.patient_id,
        payment_id=rq.payment_id,
        invoice_id=note.invoice_id if note else None,
        amount_paise=rq.amount_paise,
        reason=rq.reason,
        policy_snapshot_json={"mode": mode, "percent": percent, "requires_approval": bool(get_setting(db, ctx.branch_id, "refund_requires_approval"))},
        approved_by_staff_id=rq.decided_by_staff_id,
        refunded_at=now,
        method_value=payload.method_value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(refund)
    db.flush()
    rq.status = "processed"
    rq.refund_id = refund.id
    rq.method_value = payload.method_value
    rq.process_reference = payload.reference
    rq.processed_by_staff_id = ctx.staff_id
    rq.processed_at = now
    rq.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="refund.process", entity_type="refund_request", entity_id=rq.id, before={"status": "approved"},
        after={"status": "processed", "refund_code": refund.code, "amount_paise": rq.amount_paise, "method_value": payload.method_value, "reference": payload.reference},
        patient_id=rq.patient_id,
    )
    return _refund_out(db, ctx, rq)


def list_refunds(db: Session, ctx: CurrentUser, *, status_filter: str | None, patient_id: int | None, page: int, page_size: int) -> dict:
    stmt = select(RefundRequest).where(RefundRequest.branch_id == ctx.branch_id)
    if status_filter:
        stmt = stmt.where(RefundRequest.status == status_filter)
    if patient_id:
        stmt = stmt.where(RefundRequest.patient_id == patient_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(RefundRequest.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_refund_out(db, ctx, r) for r in rows], "total": int(total or 0), "page": page, "page_size": page_size}


def refund_options(db: Session, ctx: CurrentUser, patient_id: int) -> dict:
    """Refundable amounts the Refund form may offer, computed on the server."""
    pays = db.scalars(select(Payment).where(Payment.patient_id == patient_id, Payment.branch_id == ctx.branch_id, Payment.status == "valid")).all()
    notes = db.scalars(select(CreditNote).where(CreditNote.patient_id == patient_id, CreditNote.branch_id == ctx.branch_id, CreditNote.status == "issued")).all()
    return {
        "payments": [
            {"id": p.id, "code": p.code, "kind": p.kind, "amount_paise": p.amount_paise, "refundable_paise": refundable_for_payment(db, ctx, p)}
            for p in pays
            if refundable_for_payment(db, ctx, p) > 0
        ],
        "credit_notes": [
            {"id": n.id, "code": n.code, "amount_paise": n.amount_paise, "refundable_paise": refundable_for_credit_note(db, n)}
            for n in notes
            if refundable_for_credit_note(db, n) > 0
        ],
    }


def get_refund_receipt(db: Session, ctx: CurrentUser, request_id: int) -> dict:
    rq = _get_refund_request(db, ctx, request_id)
    if rq.status != "processed":
        raise _err(status.HTTP_409_CONFLICT, "REFUND_NOT_PROCESSED", "A refund receipt exists only after the refund is processed.")
    out = _refund_out(db, ctx, rq)
    count = _print_count(db, "refund_request", rq.id)
    out.update({"document": "refund_receipt", "print_count": count, "is_duplicate": count >= 1, "centre": _centre(db, ctx)})
    return out


def mark_refund_receipt_printed(db: Session, ctx: CurrentUser, request_id: int) -> dict:
    rq = _get_refund_request(db, ctx, request_id)
    count = _print_count(db, "refund_request", rq.id)
    write_audit(
        db, ctx, action="receipt.print" if count == 0 else "receipt.reprint", entity_type="refund_request", entity_id=rq.id,
        after={"refund_code": rq.code, "print_number": count + 1, "duplicate": count >= 1}, patient_id=rq.patient_id,
    )
    db.flush()
    return get_refund_receipt(db, ctx, rq.id)


# --------------------------------------------------------------------------- registration fee


def _registration_invoice(db: Session, patient_id: int) -> tuple[Invoice, InvoiceLine] | None:
    row = db.execute(
        select(Invoice, InvoiceLine)
        .join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
        .where(Invoice.patient_id == patient_id, InvoiceLine.source_type == "registration", Invoice.status != InvoiceStatus.VOID.value)
        .order_by(Invoice.id.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def registration_fee_action(db: Session, ctx: CurrentUser, patient_id: int, payload: RegistrationFeeRequest) -> dict:
    patient = _patient(db, patient_id)
    approver_id = None
    if payload.action == "waive":
        approver_id = resolve_approver(db, ctx, "approve.waive_dues", payload.waiver.approver)
        if approver_id is None:
            raise _err(status.HTTP_409_CONFLICT, "WAIVER_APPROVAL_REQUIRED", "Waiving the registration fee needs an approver.")
    status_now = billing_interface.get_registration_fee_status(db, patient_id)
    if status_now in ("paid", "waived"):
        raise _err(status.HTTP_409_CONFLICT, "REGISTRATION_FEE_SETTLED", "The registration fee is already settled for this patient.")
    existing = _registration_invoice(db, patient_id)
    if status_now == "due":
        if payload.action == "bill":
            raise _err(status.HTTP_409_CONFLICT, "REGISTRATION_FEE_ALREADY_BILLED", "The registration fee is already billed for this patient.")
        inv, line = existing  # type: ignore[misc]
        if inv.status != InvoiceStatus.ISSUED.value:
            raise _err(status.HTTP_409_CONFLICT, "REGISTRATION_FEE_ON_DRAFT", "The registration fee is on a draft invoice. Issue that invoice first.")
        balance = _invoice_row(db, inv.id)["balance_paise"]
        amount = min(balance, line.line_total_paise)
    else:
        item = BillItemIn(source_type="registration", source_id=patient.id)
        detail = billing_service.create_draft_invoice(db, ctx, InvoiceCreateRequest(patient_id=patient.id, items=[item]))
        if payload.action == "bill":
            return {"status": billing_interface.get_registration_fee_status(db, patient_id), "invoice_id": detail["id"], "invoice_code": detail["code"]}
        billing_service.issue_invoice(db, ctx, detail["id"], InvoiceIssueRequest())
        inv = db.get(Invoice, detail["id"])
        amount = _invoice_row(db, inv.id)["total_paise"]
    if amount <= 0:
        raise _err(status.HTTP_409_CONFLICT, "REGISTRATION_FEE_NOTHING_DUE", "There is nothing due for the registration fee.")
    if payload.action == "collect":
        pay_in = PaymentCreateRequest(
            patient_id=patient.id,
            kind="payment",
            amount_rupees=f"{amount // 100}.{amount % 100:02d}",
            method_value=payload.payment.method_value,
            reference=payload.payment.reference,
            allocations=[{"invoice_id": inv.id, "amount_rupees": f"{amount // 100}.{amount % 100:02d}"}],
        )
        payment = record_payment(db, ctx, pay_in)
        return {"status": billing_interface.get_registration_fee_status(db, patient_id), "invoice_id": inv.id, "payment_id": payment["id"], "receipt_number": payment["receipt_number"]}
    _waive(db, ctx, inv, amount, payload.waiver.reason_value, payload.waiver.note, approver_id)
    return {"status": billing_interface.get_registration_fee_status(db, patient_id), "invoice_id": inv.id}


# --------------------------------------------------------------------------- manual invoice lines


def add_manual_line(db: Session, ctx: CurrentUser, invoice_id: int, payload: ManualLineRequest) -> dict:
    inv = billing_service._get_invoice(db, ctx, invoice_id)
    if inv.status != InvoiceStatus.DRAFT.value:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_NOT_DRAFT", "Manual lines can only be added to a draft invoice.")
    fields: dict[str, str] = {}
    if payload.department_id is not None:
        dept = db.scalar(select(Department.id).where(Department.id == payload.department_id, Department.branch_id == ctx.branch_id, Department.is_active.is_(True)))
        if dept is None:
            fields["department_id"] = "Pick a department from the list."
    tax_bp = 0
    try:
        tax_bp = payload.tax_basis_points()
    except ValueError as exc:
        fields["tax_percent"] = str(exc)
    if fields:
        raise FieldValidationError(fields)
    line_id = billing_interface.append_line_to_invoice(
        db, ctx, inv,
        episode_id=inv.episode_id, source_type="manual", source_id=None, description=payload.description,
        qty=payload.qty, unit_price_paise=payload.rate_paise(), tax_basis_points=tax_bp, audit_reason=payload.reason,
    )
    line = db.get(InvoiceLine, line_id)
    line.department_id = payload.department_id
    line.service_date = _today(ctx)
    db.flush()
    return billing_service.get_invoice_detail(db, ctx, inv.id)
