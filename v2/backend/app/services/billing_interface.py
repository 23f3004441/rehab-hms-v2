"""Billing integration contract. Signatures, dataclasses, constants and error codes are FROZEN.

Billing B-1 replaced the bodies of add_invoice_line, get_patient_dues, get_patient_account and
get_registration_fee_status. `BillingNotAvailable` is kept for the contract (payment and refund
functions added in B-2 still raise it until they exist).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import Invoice, InvoiceLine, InvoiceWaiver, Refund
from app.models.enums import InvoiceKind, InvoiceStatus
from app.models.patients import Patient
from app.services.billing_math import compute_line

ALLOWED_BILLING_SOURCE_TYPES: tuple[str, ...] = (
    "registration",
    "consultation",
    "session",
    "package_instalment",
    "bed_day",
    "home_travel",
    "lab",
    "pharmacy",
    "manual",
)

BillingSourceType = Literal[
    "registration",
    "consultation",
    "session",
    "package_instalment",
    "bed_day",
    "home_travel",
    "lab",
    "pharmacy",
    "manual",
]

RegistrationFeeStatus = Literal["not_charged", "due", "paid", "waived"]


@dataclass(frozen=True)
class PatientAccount:
    """Canonical integer-paise financial summary for a patient."""

    billed_paise: int
    paid_paise: int
    advance_held_paise: int
    refunded_paise: int
    waived_paise: int
    dues_paise: int


class BillingNotAvailable(AppError):
    """Raised when a caller invokes billing writes before Billing is enabled."""

    def __init__(self, message: str = "Billing module is not enabled yet.") -> None:
        super().__init__(status.HTTP_501_NOT_IMPLEMENTED, "BILLING_NOT_AVAILABLE", message)


def add_invoice_line(
    session: Session,
    ctx: CurrentUser,
    *,
    patient_id: int,
    episode_id: int | None,
    source_type: BillingSourceType,
    source_id: int | None,
    description: str,
    qty: int,
    unit_price_paise: int,
    tax_basis_points: int = 0,
) -> int:
    """Append a chargeable line to the patient's newest draft invoice (creating one) and return `invoice_line.id`.

    The same (source_type, source_id) can be billed only once; a repeat raises 409 ALREADY_BILLED.
    The line is audited in the caller's transaction. Discount and context columns are set by the billing service.
    """
    if source_type not in ALLOWED_BILLING_SOURCE_TYPES:
        raise ValueError(f"Unsupported billing source_type: {source_type!r}")
    if qty < 1 or unit_price_paise < 0 or tax_basis_points < 0 or tax_basis_points > 10_000:
        raise ValueError("Invalid quantity, price or tax for an invoice line.")
    text_desc = (description or "").strip()
    if not text_desc:
        raise ValueError("An invoice line needs a description.")
    patient = session.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")

    invoice = session.scalar(
        select(Invoice)
        .where(
            Invoice.patient_id == patient_id,
            Invoice.branch_id == ctx.branch_id,
            Invoice.kind == InvoiceKind.CLINICAL.value,
            Invoice.status == InvoiceStatus.DRAFT.value,
        )
        .order_by(Invoice.id.desc())
        .limit(1)
    )
    if invoice is None:
        invoice = Invoice(
            code=next_code(session, CODE_PREFIXES["invoice"]),
            branch_id=ctx.branch_id,
            patient_id=patient_id,
            episode_id=episode_id,
            kind=InvoiceKind.CLINICAL.value,
            status=InvoiceStatus.DRAFT.value,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        session.add(invoice)
        session.flush()
        write_audit(
            session, ctx, action="invoice.create", entity_type="invoice", entity_id=invoice.id,
            after={"code": invoice.code, "status": invoice.status}, patient_id=patient_id, episode_id=episode_id,
        )
    elif invoice.episode_id is None and episode_id is not None:
        invoice.episode_id = episode_id
    return append_line_to_invoice(
        session, ctx, invoice,
        episode_id=episode_id, source_type=source_type, source_id=source_id, description=text_desc,
        qty=qty, unit_price_paise=unit_price_paise, tax_basis_points=tax_basis_points,
    )


def append_line_to_invoice(
    session: Session,
    ctx: CurrentUser,
    invoice: Invoice,
    *,
    episode_id: int | None,
    source_type: str,
    source_id: int | None,
    description: str,
    qty: int,
    unit_price_paise: int,
    tax_basis_points: int = 0,
    audit_reason: str | None = None,
) -> int:
    """Append one line to a specific DRAFT invoice. Shared by add_invoice_line and manual lines (never issued invoices)."""
    if invoice.status != InvoiceStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVOICE_NOT_DRAFT", "Lines can only be added to a draft invoice.")
    patient_id = invoice.patient_id
    amounts = compute_line(qty, unit_price_paise, tax_basis_points)
    line = InvoiceLine(
        invoice_id=invoice.id,
        source_type=source_type,
        source_id=source_id,
        description=description,
        qty=qty,
        unit_price_paise=unit_price_paise,
        list_price_paise=unit_price_paise,
        tax_basis_points=tax_basis_points,
        tax_paise=amounts.tax_paise,
        line_total_paise=amounts.total_paise,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    try:
        with session.begin_nested():
            session.add(line)
            session.flush()
    except IntegrityError as exc:
        raise AppError(
            status.HTTP_409_CONFLICT, "ALREADY_BILLED", "This item has already been billed."
        ) from exc
    write_audit(
        session, ctx, action="invoice_line.add", entity_type="invoice_line", entity_id=line.id,
        after={
            "invoice_id": invoice.id, "source_type": source_type, "source_id": source_id, "qty": qty,
            "unit_price_paise": unit_price_paise, "tax_paise": amounts.tax_paise, "line_total_paise": amounts.total_paise,
        },
        patient_id=patient_id, episode_id=episode_id, reason=audit_reason,
    )
    return line.id


def get_patient_dues(session: Session, patient_id: int) -> int:
    """Return total unpaid patient dues (issued invoices, after credit notes and valid payments) in integer paise."""
    value = session.execute(
        text("SELECT dues_paise FROM v_patient_balance WHERE patient_id = :p"), {"p": patient_id}
    ).scalar()
    return int(value or 0)


def get_patient_account(session: Session, patient_id: int) -> PatientAccount:
    """Return the patient's canonical integer-paise account totals."""
    billed, paid = session.execute(
        text(
            "SELECT COALESCE(SUM(vib.total_paise - vib.credit_paise), 0), COALESCE(SUM(vib.paid_paise), 0) "
            "FROM v_invoice_balance vib JOIN invoice i ON i.id = vib.invoice_id "
            "WHERE i.patient_id = :p AND i.status = 'issued' AND i.corporate_account_id IS NULL"
        ),
        {"p": patient_id},
    ).one()
    advance = session.execute(
        text("SELECT advance_held_paise FROM v_patient_balance WHERE patient_id = :p"), {"p": patient_id}
    ).scalar()
    refunded = session.scalar(select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(Refund.patient_id == patient_id))
    waived = session.scalar(select(func.coalesce(func.sum(InvoiceWaiver.amount_paise), 0)).where(InvoiceWaiver.patient_id == patient_id))
    return PatientAccount(
        billed_paise=int(billed),
        paid_paise=int(paid),
        advance_held_paise=int(advance or 0),
        refunded_paise=int(refunded or 0),
        waived_paise=int(waived or 0),
        dues_paise=get_patient_dues(session, patient_id),
    )


def get_registration_fee_status(session: Session, patient_id: int) -> RegistrationFeeStatus:
    """Return registration fee status from the patient's registration invoice line.

    not_charged: no registration line on a live invoice. due: line on a draft invoice, or on an issued invoice with a
    balance. paid: issued invoice fully settled. waived: cleared by a recorded waiver with no payment.
    """
    row = session.execute(
        select(Invoice.id, Invoice.status)
        .join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
        .where(
            Invoice.patient_id == patient_id,
            InvoiceLine.source_type == "registration",
            Invoice.status != InvoiceStatus.VOID.value,
        )
        .order_by(Invoice.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return "not_charged"
    invoice_id, inv_status = row
    if inv_status == InvoiceStatus.DRAFT.value:
        return "due"
    total, credit, waived, paid, balance = session.execute(
        text(
            "SELECT total_paise, credit_paise, waived_paise, paid_paise, balance_paise "
            "FROM v_invoice_balance WHERE invoice_id = :i"
        ),
        {"i": invoice_id},
    ).one()
    if int(balance or 0) > 0:
        return "due"
    if int(waived or 0) > 0 and int(paid or 0) <= 0:
        return "waived"
    return "paid"
