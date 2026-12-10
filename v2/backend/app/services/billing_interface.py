"""Public billing interface for clinical modules and registration fee charging."""
from __future__ import annotations

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import AuditContextLike, write_audit
from app.core.errors import AppError
from app.core.validation import MAX_MONEY_PAISE, clean_text, validate_whole_int
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import Invoice, InvoiceLine
from app.models.clinical import Episode
from app.models.enums import InvoiceKind, InvoiceSourceType, InvoiceStatus
from app.models.patients import Patient


def compute_line_amounts(
    qty: int,
    unit_price_paise: int,
    tax_basis_points: int = 0,
) -> tuple[int, int]:
    """Compute (tax_paise, line_total_paise) using integer paise and basis points."""
    subtotal = qty * unit_price_paise
    tax_paise = (subtotal * tax_basis_points + 5000) // 10000 if tax_basis_points > 0 else 0
    return tax_paise, subtotal + tax_paise


def add_line_to_invoice(
    session: Session,
    ctx: AuditContextLike,
    *,
    invoice: Invoice,
    source_type: str | InvoiceSourceType,
    source_id: int | None,
    description: str,
    qty: int,
    unit_price_paise: int,
    tax_basis_points: int = 0,
) -> InvoiceLine:
    """Append a validated line item to an existing draft invoice inside the caller's transaction."""
    if invoice.status != InvoiceStatus.DRAFT.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVOICE_NOT_DRAFT",
            "Lines can only be added to draft invoices.",
        )

    src_type_val = source_type.value if isinstance(source_type, InvoiceSourceType) else str(source_type).strip()
    try:
        src_type_val = InvoiceSourceType(src_type_val).value
    except ValueError as exc:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_SOURCE_TYPE",
            f"Invalid invoice line source type: {source_type!r}",
        ) from exc

    try:
        clean_desc = clean_text(
            description,
            min_length=1,
            max_length=200,
            allow_newlines=False,
            required=True,
            field_label="Description",
        )
        assert clean_desc is not None
        qty_val = validate_whole_int(qty, minimum=1, maximum=100_000, field_label="Quantity")
        price_val = validate_whole_int(
            unit_price_paise,
            minimum=0,
            maximum=MAX_MONEY_PAISE,
            field_label="Unit price",
        )
        bps_val = validate_whole_int(
            tax_basis_points,
            minimum=0,
            maximum=10_000,
            field_label="Tax basis points",
        )
        src_id_val: int | None = None
        if source_id is not None:
            src_id_val = validate_whole_int(source_id, minimum=1, field_label="Source ID")
    except ValueError as exc:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            str(exc),
        ) from exc

    if src_id_val is not None:
        existing_line = session.scalar(
            select(InvoiceLine).where(
                InvoiceLine.source_type == src_type_val,
                InvoiceLine.source_id == src_id_val,
            )
        )
        if existing_line is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DUPLICATE_CHARGE",
                f"A charge already exists for {src_type_val} #{src_id_val}.",
            )

    tax_paise, line_total_paise = compute_line_amounts(qty_val, price_val, bps_val)
    if line_total_paise > MAX_MONEY_PAISE:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "LINE_TOTAL_TOO_LARGE",
            "Invoice line total exceeds maximum allowed amount.",
        )

    staff_id = getattr(ctx, "staff_id", None)
    line = InvoiceLine(
        invoice_id=invoice.id,
        source_type=src_type_val,
        source_id=src_id_val,
        description=clean_desc,
        qty=qty_val,
        unit_price_paise=price_val,
        tax_basis_points=bps_val,
        tax_paise=tax_paise,
        line_total_paise=line_total_paise,
        created_by_staff_id=staff_id,
        updated_by_staff_id=staff_id,
    )
    try:
        with session.begin_nested():
            session.add(line)
            session.flush()
    except IntegrityError as exc:
        if src_id_val is not None:
            dup = session.scalar(
                select(InvoiceLine.id).where(
                    InvoiceLine.source_type == src_type_val,
                    InvoiceLine.source_id == src_id_val,
                )
            )
            if dup is not None:
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "DUPLICATE_CHARGE",
                    f"A charge already exists for {src_type_val} #{src_id_val}.",
                ) from exc
        raise

    write_audit(
        session,
        ctx,
        action="invoice_line.add",
        entity_type="invoice_line",
        entity_id=line.id,
        after={
            "invoice_id": invoice.id,
            "invoice_code": invoice.code,
            "source_type": line.source_type,
            "source_id": line.source_id,
            "description": line.description,
            "qty": line.qty,
            "unit_price_paise": line.unit_price_paise,
            "tax_basis_points": line.tax_basis_points,
            "tax_paise": line.tax_paise,
            "line_total_paise": line.line_total_paise,
        },
        patient_id=invoice.patient_id,
        episode_id=invoice.episode_id,
    )
    return line


def add_invoice_line(
    session: Session,
    ctx,
    *,
    patient_id,
    episode_id,
    source_type,
    source_id,
    description,
    qty,
    unit_price_paise,
    tax_basis_points=0,
):
    """Add a billable line to the patient's open draft clinical invoice (creating one if needed).

    Runs inside the caller's database transaction and never calls session.commit().
    """
    if patient_id is None:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "PATIENT_REQUIRED",
            "Patient ID is required to add a clinical invoice line.",
        )

    patient = session.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    branch_id = getattr(ctx, "branch_id", None) or patient.home_branch_id
    if patient.home_branch_id != branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found in branch.")

    ep_id: int | None = None
    if episode_id is not None:
        episode = session.get(Episode, episode_id)
        if episode is None or episode.branch_id != branch_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "EPISODE_NOT_FOUND", "Episode not found.")
        if episode.patient_id != patient.id:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "EPISODE_PATIENT_MISMATCH",
                "Episode does not belong to the specified patient.",
            )
        ep_id = episode.id

    ep_filter = Invoice.episode_id == ep_id if ep_id is not None else Invoice.episode_id.is_(None)
    invoice = session.scalar(
        select(Invoice)
        .where(
            Invoice.branch_id == branch_id,
            Invoice.patient_id == patient.id,
            Invoice.kind == InvoiceKind.CLINICAL.value,
            Invoice.status == InvoiceStatus.DRAFT.value,
            ep_filter,
        )
        .order_by(Invoice.id.desc())
        .limit(1)
    )

    if invoice is None:
        staff_id = getattr(ctx, "staff_id", None)
        invoice = Invoice(
            code=next_code(session, CODE_PREFIXES["invoice"]),
            branch_id=branch_id,
            patient_id=patient.id,
            episode_id=ep_id,
            kind=InvoiceKind.CLINICAL.value,
            status=InvoiceStatus.DRAFT.value,
            created_by_staff_id=staff_id,
            updated_by_staff_id=staff_id,
        )
        session.add(invoice)
        session.flush()
        write_audit(
            session,
            ctx,
            action="invoice.create",
            entity_type="invoice",
            entity_id=invoice.id,
            after={
                "code": invoice.code,
                "branch_id": invoice.branch_id,
                "patient_id": invoice.patient_id,
                "episode_id": invoice.episode_id,
                "kind": invoice.kind,
                "status": invoice.status,
            },
            patient_id=invoice.patient_id,
            episode_id=invoice.episode_id,
        )
        session.flush()

    return add_line_to_invoice(
        session,
        ctx,
        invoice=invoice,
        source_type=source_type,
        source_id=source_id,
        description=description,
        qty=qty,
        unit_price_paise=unit_price_paise,
        tax_basis_points=tax_basis_points,
    )


def get_patient_dues(session, patient_id):
    """Return total outstanding dues in integer paise for `patient_id` from v_patient_balance."""
    val = session.execute(
        text("SELECT dues_paise FROM v_patient_balance WHERE patient_id = :pid"),
        {"pid": int(patient_id)},
    ).scalar_one_or_none()
    return int(val or 0)
