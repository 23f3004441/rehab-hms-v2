"""Billing domain service: invoices, payments, advances, dues, refunds, waivers, day close, and receipts."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError, escape_like, validate_search_query
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import (
    CreditApplication,
    DayClose,
    Invoice,
    InvoiceLine,
    Payment,
    PaymentAllocation,
    Refund,
)
from app.models.care_plan import DuesWaiver
from app.models.catalogues import ServiceItem
from app.models.clinical import Episode
from app.models.enums import (
    DayCloseStatus,
    InvoiceKind,
    InvoiceSourceType,
    InvoiceStatus,
    PaymentKind,
    PaymentStatus,
    RefListKey,
    ServiceKind,
    enum_values,
)
from app.models.foundation import Branch, RefItem, Staff
from app.models.patients import Patient
from app.schemas.admin import paise_to_rupees_str
from app.schemas.billing import (
    AdvanceApplyOut,
    AdvanceApplyRequest,
    BillingOptionsOut,
    BillingServiceItemOut,
    DayCloseCreateRequest,
    DayCloseModeSummaryOut,
    DayClosePreviewOut,
    DayCloseRecordOut,
    DayCloseReopenRequest,
    DuesWaiverCreateRequest,
    DuesWaiverOut,
    DuesWaiverPageOut,
    InvoiceAddLineRequest,
    InvoiceAllocationOut,
    InvoiceCreateRequest,
    InvoiceCreditOut,
    InvoiceDetailOut,
    InvoiceLineInput,
    InvoiceLineOut,
    InvoiceListItemOut,
    InvoicePageOut,
    InvoiceVoidRequest,
    PatientBillingSummaryOut,
    PatientDuesPageOut,
    PatientDuesRowOut,
    PatientEpisodeBriefOut,
    PaymentAllocateRequest,
    PaymentAllocationItemOut,
    PaymentCreateRequest,
    PaymentOut,
    PaymentPageOut,
    PaymentReverseRequest,
    ReceiptAllocationOut,
    ReceiptLineOut,
    ReceiptOut,
    RefundCreateRequest,
    RefundOut,
    RefundPageOut,
    resolve_money_input,
)
from app.schemas.patients import OptionItemOut
from app.services.availability import branch_today_local
from app.services.billing_interface import add_invoice_line, add_line_to_invoice, get_patient_dues
from app.services.patient_service import mask_phone

_SERVICE_TO_SOURCE_MAP: dict[str, InvoiceSourceType] = {
    ServiceKind.REGISTRATION.value: InvoiceSourceType.REGISTRATION,
    ServiceKind.CONSULTATION.value: InvoiceSourceType.CONSULTATION,
    ServiceKind.FOLLOW_UP.value: InvoiceSourceType.CONSULTATION,
    ServiceKind.SESSION.value: InvoiceSourceType.SESSION,
    ServiceKind.HOME_TRAVEL.value if hasattr(ServiceKind, "HOME_TRAVEL") else ServiceKind.HOME_VISIT_TRAVEL.value: InvoiceSourceType.HOME_TRAVEL,
    ServiceKind.BED_DAY.value: InvoiceSourceType.BED_DAY,
}


def signed_paise_to_rupees_str(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    whole, frac = divmod(abs(paise), 100)
    return f"{sign}{whole}.{frac:02d}"


def _acquire_patient_lock(db: Session, patient_id: int) -> Patient | None:
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        if not db.new and not db.dirty and not db.deleted:
            if db.in_transaction():
                db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
        return db.get(Patient, patient_id)
    return db.scalar(select(Patient).where(Patient.id == patient_id).with_for_update())


def _acquire_branch_lock(db: Session, branch_id: int) -> Branch | None:
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        if not db.new and not db.dirty and not db.deleted:
            if db.in_transaction():
                db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
        return db.get(Branch, branch_id)
    return db.scalar(select(Branch).where(Branch.id == branch_id).with_for_update())


def _day_utc_bounds(business_date: date, branch_timezone: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(branch_timezone)
    start_utc = datetime.combine(business_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    end_utc = (datetime.combine(business_date, time.min, tzinfo=tz) + timedelta(days=1)).astimezone(timezone.utc)
    return start_utc, end_utc


def _resolve_payment_method(db: Session, raw_value: str) -> str:
    rows = db.scalars(
        select(RefItem)
        .where(RefItem.list_key == RefListKey.PAYMENT_METHOD.value, RefItem.is_active.is_(True))
        .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
    ).all()
    lookup = {r.value.strip().lower(): r.value for r in rows}
    matched = lookup.get(raw_value.strip().lower())
    if matched is None:
        raise FieldValidationError({"method_value": f"Unknown or inactive payment method: {raw_value.strip()!r}."})
    return matched


def _ensure_date_not_closed(db: Session, branch_id: int, business_date: date) -> None:
    dc = db.scalar(
        select(DayClose).where(
            DayClose.branch_id == branch_id,
            DayClose.business_date == business_date,
        )
    )
    if dc is not None and dc.status == DayCloseStatus.CLOSED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DAY_CLOSED",
            f"Business date {business_date.isoformat()} is closed. Reopen the day before changing payments or refunds.",
        )


def _get_invoice_balance_map(db: Session, invoice_ids: list[int]) -> dict[int, tuple[int, int, int]]:
    if not invoice_ids:
        return {}
    placeholders = ", ".join(f":id_{i}" for i in range(len(invoice_ids)))
    params = {f"id_{i}": inv_id for i, inv_id in enumerate(invoice_ids)}
    rows = db.execute(
        text(f"SELECT invoice_id, total_paise, paid_paise, balance_paise FROM v_invoice_balance WHERE invoice_id IN ({placeholders})"),
        params,
    ).all()
    return {int(r[0]): (int(r[1]), int(r[2]), int(r[3])) for r in rows}


def _get_patient_balance_tuple(db: Session, patient_id: int) -> tuple[int, int]:
    row = db.execute(
        text("SELECT dues_paise, advance_held_paise FROM v_patient_balance WHERE patient_id = :pid"),
        {"pid": patient_id},
    ).first()
    if row is None:
        return 0, 0
    return int(row[0] or 0), int(row[1] or 0)


def _get_patient_waived_paise(db: Session, patient_id: int) -> int:
    val = db.scalar(
        select(func.coalesce(func.sum(DuesWaiver.amount_paise), 0))
        .join(Episode, Episode.id == DuesWaiver.episode_id)
        .where(Episode.patient_id == patient_id)
    )
    return int(val or 0)


def _get_payment_unallocated_map(db: Session, payment_ids: list[int]) -> dict[int, int]:
    if not payment_ids:
        return {}
    placeholders = ", ".join(f":id_{i}" for i in range(len(payment_ids)))
    params = {f"id_{i}": pid for i, pid in enumerate(payment_ids)}
    rows = db.execute(
        text(f"SELECT payment_id, unallocated_paise FROM v_payment_unallocated WHERE payment_id IN ({placeholders})"),
        params,
    ).all()
    return {int(r[0]): int(r[1] or 0) for r in rows}


def _staff_name_map(db: Session, staff_ids: set[int]) -> dict[int, str]:
    clean_ids = [sid for sid in staff_ids if sid is not None]
    if not clean_ids:
        return {}
    rows = db.execute(select(Staff.id, Staff.full_name).where(Staff.id.in_(clean_ids))).all()
    return {int(r[0]): str(r[1]) for r in rows}


def _service_item_out(row: ServiceItem) -> BillingServiceItemOut:
    return BillingServiceItemOut(
        id=row.id,
        code=row.code,
        name=row.name,
        kind=row.kind,
        pricing=row.pricing,
        price_paise=row.price_paise,
        price_rupees=paise_to_rupees_str(row.price_paise),
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
    )


def get_billing_options(db: Session, ctx: CurrentUser) -> BillingOptionsOut:
    methods = db.scalars(
        select(RefItem)
        .where(RefItem.list_key == RefListKey.PAYMENT_METHOD.value, RefItem.is_active.is_(True))
        .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
    ).all()
    services = db.scalars(
        select(ServiceItem)
        .where(ServiceItem.branch_id == ctx.branch_id, ServiceItem.is_active.is_(True))
        .order_by(ServiceItem.kind.asc(), ServiceItem.name.asc())
    ).all()
    reg_item = next((s for s in services if s.kind == ServiceKind.REGISTRATION.value), None)
    refund_policy = get_setting(db, ctx.branch_id, "refund_policy")

    def _opts(vals: tuple[str, ...]) -> list[OptionItemOut]:
        return [OptionItemOut(value=v, label=v.replace("_", " ").capitalize()) for v in vals]

    return BillingOptionsOut(
        payment_methods=[OptionItemOut(value=m.value, label=m.label) for m in methods],
        invoice_statuses=_opts(enum_values(InvoiceStatus)),
        payment_kinds=_opts(enum_values(PaymentKind)),
        payment_statuses=_opts(enum_values(PaymentStatus)),
        source_types=_opts(enum_values(InvoiceSourceType)),
        refund_policy=refund_policy,
        service_items=[_service_item_out(s) for s in services],
        registration_fee_item=_service_item_out(reg_item) if reg_item else None,
    )


def search_billing_patients(db: Session, ctx: CurrentUser, q: str | None) -> list[PatientDuesRowOut]:
    clean_q = validate_search_query(q)
    stmt = select(Patient).where(Patient.home_branch_id == ctx.branch_id)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(
            or_(
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
                Patient.phone.ilike(like, escape="\\"),
            )
        )
    patients = db.scalars(stmt.order_by(Patient.id.desc()).limit(25)).all()
    out: list[PatientDuesRowOut] = []
    for pt in patients:
        dues, adv = _get_patient_balance_tuple(db, pt.id)
        waived = _get_patient_waived_paise(db, pt.id)
        net_dues = max(0, dues - waived)
        open_cnt = int(
            db.scalar(
                select(func.count(Invoice.id)).where(
                    Invoice.patient_id == pt.id,
                    Invoice.status == InvoiceStatus.ISSUED.value,
                )
            )
            or 0
        )
        out.append(
            PatientDuesRowOut(
                patient_id=pt.id,
                patient_code=pt.code,
                full_name=pt.full_name,
                masked_phone=mask_phone(pt.phone),
                dues_paise=dues,
                dues_rupees=paise_to_rupees_str(dues),
                advance_held_paise=adv,
                advance_held_rupees=paise_to_rupees_str(adv),
                waived_paise=waived,
                waived_rupees=paise_to_rupees_str(waived),
                net_dues_paise=net_dues,
                net_dues_rupees=paise_to_rupees_str(net_dues),
                open_invoice_count=open_cnt,
            )
        )
    return out


# ---- Invoices ----


def _invoice_list_items(db: Session, invoices: list[Invoice]) -> list[InvoiceListItemOut]:
    if not invoices:
        return []
    inv_ids = [inv.id for inv in invoices]
    bal_map = _get_invoice_balance_map(db, inv_ids)

    line_counts = {
        int(r[0]): int(r[1])
        for r in db.execute(
            select(InvoiceLine.invoice_id, func.count(InvoiceLine.id))
            .where(InvoiceLine.invoice_id.in_(inv_ids))
            .group_by(InvoiceLine.invoice_id)
        ).all()
    }
    pt_ids = {inv.patient_id for inv in invoices if inv.patient_id is not None}
    ep_ids = {inv.episode_id for inv in invoices if inv.episode_id is not None}

    pt_map = {
        p.id: p
        for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()
    } if pt_ids else {}
    ep_map = {
        e.id: e
        for e in db.scalars(select(Episode).where(Episode.id.in_(ep_ids))).all()
    } if ep_ids else {}

    out: list[InvoiceListItemOut] = []
    for inv in invoices:
        total_p, paid_p, bal_p = bal_map.get(inv.id, (0, 0, 0))
        pt = pt_map.get(inv.patient_id) if inv.patient_id else None
        ep = ep_map.get(inv.episode_id) if inv.episode_id else None
        out.append(
            InvoiceListItemOut(
                id=inv.id,
                code=inv.code,
                branch_id=inv.branch_id,
                patient_id=inv.patient_id,
                patient_code=pt.code if pt else None,
                patient_name=pt.full_name if pt else None,
                walk_in_name=inv.walk_in_name,
                episode_id=inv.episode_id,
                episode_code=ep.code if ep else None,
                kind=InvoiceKind(inv.kind),
                status=InvoiceStatus(inv.status),
                issued_at=ensure_utc(inv.issued_at),
                created_at=ensure_utc(inv.created_at) or utc_now(),
                line_count=line_counts.get(inv.id, 0),
                total_paise=total_p,
                total_rupees=paise_to_rupees_str(total_p),
                paid_paise=paid_p,
                paid_rupees=paise_to_rupees_str(paid_p),
                balance_paise=bal_p,
                balance_rupees=paise_to_rupees_str(bal_p),
            )
        )
    return out


def _build_invoice_detail(db: Session, inv: Invoice) -> InvoiceDetailOut:
    summary = _invoice_list_items(db, [inv])[0]
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == inv.id).order_by(InvoiceLine.id.asc())
    ).all()
    tax_total = sum(ln.tax_paise for ln in lines)
    subtotal = sum(ln.line_total_paise - ln.tax_paise for ln in lines)

    alloc_rows = db.execute(
        select(PaymentAllocation, Payment)
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(PaymentAllocation.invoice_id == inv.id)
        .order_by(PaymentAllocation.id.asc())
    ).all()
    credit_rows = db.execute(
        select(CreditApplication, Payment, Staff)
        .join(Payment, Payment.id == CreditApplication.payment_id)
        .join(Staff, Staff.id == CreditApplication.by_staff_id)
        .where(CreditApplication.invoice_id == inv.id)
        .order_by(CreditApplication.id.asc())
    ).all()

    return InvoiceDetailOut(
        **summary.model_dump(),
        void_reason=inv.void_reason,
        tax_total_paise=tax_total,
        tax_total_rupees=paise_to_rupees_str(tax_total),
        subtotal_paise=subtotal,
        subtotal_rupees=paise_to_rupees_str(subtotal),
        lines=[
            InvoiceLineOut(
                id=ln.id,
                invoice_id=ln.invoice_id,
                source_type=InvoiceSourceType(ln.source_type),
                source_id=ln.source_id,
                description=ln.description,
                qty=ln.qty,
                unit_price_paise=ln.unit_price_paise,
                unit_price_rupees=paise_to_rupees_str(ln.unit_price_paise),
                tax_basis_points=ln.tax_basis_points,
                tax_paise=ln.tax_paise,
                tax_rupees=paise_to_rupees_str(ln.tax_paise),
                line_total_paise=ln.line_total_paise,
                line_total_rupees=paise_to_rupees_str(ln.line_total_paise),
            )
            for ln in lines
        ],
        allocations=[
            InvoiceAllocationOut(
                id=pa.id,
                payment_id=pa.payment_id,
                payment_code=p.code,
                method_value=p.method_value,
                business_date=p.business_date,
                payment_status=PaymentStatus(p.status),
                amount_paise=pa.amount_paise,
                amount_rupees=paise_to_rupees_str(pa.amount_paise),
            )
            for pa, p in alloc_rows
        ],
        credit_applications=[
            InvoiceCreditOut(
                id=ca.id,
                payment_id=ca.payment_id,
                payment_code=p.code,
                by_staff_name=st.full_name,
                at=ensure_utc(ca.at) or utc_now(),
                amount_paise=ca.amount_paise,
                amount_rupees=paise_to_rupees_str(ca.amount_paise),
            )
            for ca, p, st in credit_rows
        ],
    )


def list_invoices(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    patient_id: int | None = None,
    episode_id: int | None = None,
    status_filter: InvoiceStatus | None = None,
    unpaid_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> InvoicePageOut:
    stmt = select(Invoice).where(Invoice.branch_id == ctx.branch_id)
    if patient_id is not None:
        stmt = stmt.where(Invoice.patient_id == patient_id)
    if episode_id is not None:
        stmt = stmt.where(Invoice.episode_id == episode_id)
    if status_filter is not None:
        stmt = stmt.where(Invoice.status == status_filter.value)
    if unpaid_only:
        stmt = stmt.where(
            Invoice.status == InvoiceStatus.ISSUED.value,
            text(
                "EXISTS (SELECT 1 FROM v_invoice_balance vib WHERE vib.invoice_id = invoice.id AND vib.balance_paise > 0)"
            ),
        )
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.outerjoin(Patient, Patient.id == Invoice.patient_id).where(
            or_(
                Invoice.code.ilike(like, escape="\\"),
                Invoice.walk_in_name.ilike(like, escape="\\"),
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Invoice.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return InvoicePageOut(
        items=_invoice_list_items(db, rows),
        total=total,
        page=page,
        page_size=page_size,
    )


def get_invoice_detail(db: Session, ctx: CurrentUser, invoice_id: int) -> InvoiceDetailOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    return _build_invoice_detail(db, inv)


def _resolve_line_input(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    line_in: InvoiceLineInput,
) -> tuple[str, int | None, str, int, int, int]:
    """Return (source_type, source_id, description, qty, unit_price_paise, tax_basis_points)."""
    if line_in.service_item_id is not None:
        srv = db.get(ServiceItem, line_in.service_item_id)
        if srv is None or srv.branch_id != ctx.branch_id or not srv.is_active:
            raise FieldValidationError({"service_item_id": "Active service item not found in branch."})
        desc = line_in.description or srv.name
        if line_in.unit_price_paise is not None or line_in.unit_price_rupees is not None:
            price = resolve_money_input(
                paise=line_in.unit_price_paise,
                rupees=line_in.unit_price_rupees,
                field_label="Unit price",
                allow_zero=True,
                required=True,
            )
            assert price is not None
        else:
            price = srv.price_paise
        bps = (
            line_in.tax_basis_points
            if line_in.tax_basis_points is not None
            else (srv.tax_basis_points if srv.tax_enabled else 0)
        )
        src_type = line_in.source_type.value
        src_id = line_in.source_id
        if srv.kind == ServiceKind.REGISTRATION.value and src_id is None:
            src_type = InvoiceSourceType.REGISTRATION.value
            src_id = patient_id
        elif src_type == InvoiceSourceType.MANUAL.value and src_id is not None:
            src_type = _SERVICE_TO_SOURCE_MAP.get(srv.kind, InvoiceSourceType.MANUAL).value
        return src_type, src_id, desc, line_in.qty, price, bps

    assert line_in.description is not None
    price = resolve_money_input(
        paise=line_in.unit_price_paise,
        rupees=line_in.unit_price_rupees,
        field_label="Unit price",
        allow_zero=True,
        required=True,
    )
    assert price is not None
    bps = line_in.tax_basis_points if line_in.tax_basis_points is not None else 0
    return line_in.source_type.value, line_in.source_id, line_in.description, line_in.qty, price, bps


def create_invoice(db: Session, ctx: CurrentUser, payload: InvoiceCreateRequest) -> InvoiceDetailOut:
    patient = db.get(Patient, payload.patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    if payload.episode_id is not None:
        ep = db.get(Episode, payload.episode_id)
        if ep is None or ep.branch_id != ctx.branch_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "EPISODE_NOT_FOUND", "Episode not found.")
        if ep.patient_id != patient.id:
            raise FieldValidationError({"episode_id": "Episode does not belong to this patient."})

    inv = Invoice(
        code=next_code(db, CODE_PREFIXES["invoice"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        episode_id=payload.episode_id,
        kind=InvoiceKind.CLINICAL.value,
        status=InvoiceStatus.DRAFT.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(inv)
    db.flush()

    write_audit(
        db,
        ctx,
        action="invoice.create",
        entity_type="invoice",
        entity_id=inv.id,
        after={
            "code": inv.code,
            "patient_id": inv.patient_id,
            "episode_id": inv.episode_id,
            "status": inv.status,
        },
        patient_id=inv.patient_id,
        episode_id=inv.episode_id,
    )

    for line_in in payload.lines:
        src_type, src_id, desc, qty, price, bps = _resolve_line_input(db, ctx, patient.id, line_in)
        add_line_to_invoice(
            db,
            ctx,
            invoice=inv,
            source_type=src_type,
            source_id=src_id,
            description=desc,
            qty=qty,
            unit_price_paise=price,
            tax_basis_points=bps,
        )

    if payload.issue_now:
        now = utc_now()
        inv.status = InvoiceStatus.ISSUED.value
        inv.issued_at = now
        inv.updated_by_staff_id = ctx.staff_id
        write_audit(
            db,
            ctx,
            action="invoice.issue",
            entity_type="invoice",
            entity_id=inv.id,
            before={"status": InvoiceStatus.DRAFT.value},
            after={"status": InvoiceStatus.ISSUED.value, "issued_at": now.isoformat()},
            patient_id=inv.patient_id,
            episode_id=inv.episode_id,
        )

    db.commit()
    return _build_invoice_detail(db, inv)


def add_invoice_line_api(
    db: Session,
    ctx: CurrentUser,
    invoice_id: int,
    payload: InvoiceAddLineRequest,
) -> InvoiceDetailOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    if inv.patient_id is None:
        raise AppError(status.HTTP_409_CONFLICT, "COUNTER_SALE_READONLY", "Walk-in counter sales cannot be edited here.")
    src_type, src_id, desc, qty, price, bps = _resolve_line_input(db, ctx, inv.patient_id, payload)
    add_line_to_invoice(
        db,
        ctx,
        invoice=inv,
        source_type=src_type,
        source_id=src_id,
        description=desc,
        qty=qty,
        unit_price_paise=price,
        tax_basis_points=bps,
    )
    inv.updated_by_staff_id = ctx.staff_id
    db.commit()
    return _build_invoice_detail(db, inv)


def remove_draft_invoice_line(
    db: Session,
    ctx: CurrentUser,
    invoice_id: int,
    line_id: int,
) -> InvoiceDetailOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    if inv.status != InvoiceStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVOICE_NOT_DRAFT", "Lines can only be removed from draft invoices.")

    line = db.get(InvoiceLine, line_id)
    if line is None or line.invoice_id != inv.id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_LINE_NOT_FOUND", "Invoice line not found.")

    before = {
        "invoice_id": inv.id,
        "source_type": line.source_type,
        "source_id": line.source_id,
        "description": line.description,
        "qty": line.qty,
        "line_total_paise": line.line_total_paise,
    }
    db.delete(line)
    inv.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="invoice_line.remove",
        entity_type="invoice_line",
        entity_id=line_id,
        before=before,
        patient_id=inv.patient_id,
        episode_id=inv.episode_id,
    )
    db.commit()
    return _build_invoice_detail(db, inv)


def issue_invoice(db: Session, ctx: CurrentUser, invoice_id: int) -> InvoiceDetailOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    if inv.status != InvoiceStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only draft invoices can be issued.")

    line_count = int(
        db.scalar(select(func.count(InvoiceLine.id)).where(InvoiceLine.invoice_id == inv.id)) or 0
    )
    if line_count == 0:
        raise AppError(status.HTTP_409_CONFLICT, "EMPTY_INVOICE", "Add at least one line item before issuing an invoice.")

    now = utc_now()
    inv.status = InvoiceStatus.ISSUED.value
    inv.issued_at = now
    inv.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="invoice.issue",
        entity_type="invoice",
        entity_id=inv.id,
        before={"status": InvoiceStatus.DRAFT.value, "issued_at": None},
        after={"status": InvoiceStatus.ISSUED.value, "issued_at": now.isoformat()},
        patient_id=inv.patient_id,
        episode_id=inv.episode_id,
    )
    db.commit()
    return _build_invoice_detail(db, inv)


def void_invoice(
    db: Session,
    ctx: CurrentUser,
    invoice_id: int,
    payload: InvoiceVoidRequest,
) -> InvoiceDetailOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    if inv.status == InvoiceStatus.VOID.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_VOID", "Invoice is already void.")

    bal_map = _get_invoice_balance_map(db, [inv.id])
    _total, paid_p, _bal = bal_map.get(inv.id, (0, 0, 0))
    if paid_p > 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVOICE_HAS_PAYMENTS",
            "Reverse payments or credit applications before voiding this invoice.",
        )

    before = {"status": inv.status, "void_reason": inv.void_reason}
    inv.status = InvoiceStatus.VOID.value
    inv.void_reason = payload.reason
    inv.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="invoice.void",
        entity_type="invoice",
        entity_id=inv.id,
        before=before,
        after={"status": inv.status, "void_reason": inv.void_reason},
        patient_id=inv.patient_id,
        episode_id=inv.episode_id,
        reason=payload.reason,
    )
    db.commit()
    return _build_invoice_detail(db, inv)


def bill_registration_fee(db: Session, ctx: CurrentUser, patient_id: int) -> InvoiceDetailOut:
    patient = db.get(Patient, patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    reg_item = db.scalar(
        select(ServiceItem).where(
            ServiceItem.branch_id == ctx.branch_id,
            ServiceItem.kind == ServiceKind.REGISTRATION.value,
            ServiceItem.is_active.is_(True),
        )
    )
    if reg_item is None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REGISTRATION_FEE_NOT_CONFIGURED",
            "No active registration fee service item is configured for this branch.",
        )

    line = add_invoice_line(
        db,
        ctx,
        patient_id=patient.id,
        episode_id=None,
        source_type=InvoiceSourceType.REGISTRATION.value,
        source_id=patient.id,
        description=reg_item.name,
        qty=1,
        unit_price_paise=reg_item.price_paise,
        tax_basis_points=reg_item.tax_basis_points if reg_item.tax_enabled else 0,
    )
    inv = db.get(Invoice, line.invoice_id)
    assert inv is not None
    db.commit()
    return _build_invoice_detail(db, inv)


# ---- Payments & Advance Deposits ----


def _payments_to_out(db: Session, payments: list[Payment]) -> list[PaymentOut]:
    if not payments:
        return []
    pay_ids = [p.id for p in payments]
    unalloc_map = _get_payment_unallocated_map(db, pay_ids)
    pt_ids = {p.patient_id for p in payments}
    staff_ids = {p.received_by_staff_id for p in payments}

    pt_map = {p.id: p for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()}
    staff_map = _staff_name_map(db, staff_ids)

    alloc_rows = db.execute(
        select(PaymentAllocation, Invoice.code)
        .outerjoin(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.payment_id.in_(pay_ids))
        .order_by(PaymentAllocation.id.asc())
    ).all()
    allocs_by_payment: dict[int, list[PaymentAllocationItemOut]] = {}
    for pa, inv_code in alloc_rows:
        allocs_by_payment.setdefault(pa.payment_id, []).append(
            PaymentAllocationItemOut(
                id=pa.id,
                invoice_id=pa.invoice_id,
                invoice_code=inv_code,
                amount_paise=pa.amount_paise,
                amount_rupees=paise_to_rupees_str(pa.amount_paise),
            )
        )

    out: list[PaymentOut] = []
    for p in payments:
        pt = pt_map[p.patient_id]
        unalloc = unalloc_map.get(p.id, 0)
        out.append(
            PaymentOut(
                id=p.id,
                code=p.code,
                branch_id=p.branch_id,
                patient_id=p.patient_id,
                patient_code=pt.code,
                patient_name=pt.full_name,
                business_date=p.business_date,
                received_at=ensure_utc(p.received_at) or utc_now(),
                amount_paise=p.amount_paise,
                amount_rupees=paise_to_rupees_str(p.amount_paise),
                unallocated_paise=unalloc,
                unallocated_rupees=paise_to_rupees_str(unalloc),
                method_value=p.method_value,
                reference=p.reference,
                kind=PaymentKind(p.kind),
                status=PaymentStatus(p.status),
                reversed_reason=p.reversed_reason,
                received_by_staff_id=p.received_by_staff_id,
                received_by_staff_name=staff_map.get(p.received_by_staff_id, "Staff"),
                allocations=allocs_by_payment.get(p.id, []),
            )
        )
    return out


def list_payments(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    patient_id: int | None = None,
    kind_filter: PaymentKind | None = None,
    status_filter: PaymentStatus | None = None,
    business_date: date | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaymentPageOut:
    stmt = select(Payment).where(Payment.branch_id == ctx.branch_id)
    if patient_id is not None:
        stmt = stmt.where(Payment.patient_id == patient_id)
    if kind_filter is not None:
        stmt = stmt.where(Payment.kind == kind_filter.value)
    if status_filter is not None:
        stmt = stmt.where(Payment.status == status_filter.value)
    if business_date is not None:
        stmt = stmt.where(Payment.business_date == business_date)
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.join(Patient, Patient.id == Payment.patient_id).where(
            or_(
                Payment.code.ilike(like, escape="\\"),
                Payment.reference.ilike(like, escape="\\"),
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Payment.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaymentPageOut(
        items=_payments_to_out(db, rows),
        total=total,
        page=page,
        page_size=page_size,
    )


def _apply_payment_allocations(
    db: Session,
    ctx: CurrentUser,
    *,
    payment: Payment,
    allocations: list[tuple[int, int]],
    max_available: int,
) -> None:
    if not allocations:
        return
    seen_inv: set[int] = set()
    total_alloc = 0
    for inv_id, amt in allocations:
        if inv_id in seen_inv:
            raise FieldValidationError({"allocations": f"Duplicate invoice #{inv_id} in allocations."})
        seen_inv.add(inv_id)
        total_alloc += amt

    if total_alloc > max_available:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALLOCATION_EXCEEDS_PAYMENT",
            "Total allocation exceeds payment unallocated amount.",
        )

    bal_map = _get_invoice_balance_map(db, [inv_id for inv_id, _ in allocations])
    for inv_id, amt in allocations:
        inv = db.get(Invoice, inv_id)
        if inv is None or inv.branch_id != ctx.branch_id or inv.patient_id != payment.patient_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", f"Invoice #{inv_id} not found for this patient.")
        if inv.status != InvoiceStatus.ISSUED.value:
            raise AppError(status.HTTP_409_CONFLICT, "INVOICE_NOT_ISSUED", f"Invoice {inv.code} is not issued.")
        _tot, _paid, bal = bal_map.get(inv.id, (0, 0, 0))
        if amt > bal:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ALLOCATION_EXCEEDS_BALANCE",
                f"Allocation for {inv.code} exceeds its outstanding balance.",
            )
        alloc = PaymentAllocation(
            payment_id=payment.id,
            invoice_id=inv.id,
            amount_paise=amt,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(alloc)
        db.flush()
        write_audit(
            db,
            ctx,
            action="payment_allocation.create",
            entity_type="payment_allocation",
            entity_id=alloc.id,
            after={
                "payment_id": payment.id,
                "payment_code": payment.code,
                "invoice_id": inv.id,
                "invoice_code": inv.code,
                "amount_paise": amt,
            },
            patient_id=payment.patient_id,
            episode_id=inv.episode_id,
        )


def record_payment(db: Session, ctx: CurrentUser, payload: PaymentCreateRequest) -> PaymentOut:
    _acquire_patient_lock(db, payload.patient_id)
    patient = db.get(Patient, payload.patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    local_today = branch_today_local(ctx.branch_timezone)
    bdate = payload.business_date or local_today
    if bdate > local_today:
        raise FieldValidationError({"business_date": "Business date cannot be in the future."})

    # Rule S3: Block payments on a closed business date
    _ensure_date_not_closed(db, ctx.branch_id, bdate)

    canonical_method = _resolve_payment_method(db, payload.method_value)
    amount_paise = resolve_money_input(
        paise=payload.amount_paise,
        rupees=payload.amount_rupees,
        field_label="Payment amount",
        allow_zero=False,
        required=True,
    )
    assert amount_paise is not None

    # Rule S1: Payment cannot exceed what is due unless kind = 'advance_deposit'
    if payload.kind == PaymentKind.PAYMENT:
        dues = get_patient_dues(db, patient.id)
        if dues <= 0 or amount_paise > dues:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "PAYMENT_EXCEEDS_DUES",
                "Payment exceeds patient dues. Record excess as an advance deposit instead.",
            )

    now = utc_now()
    payment = Payment(
        code=next_code(db, CODE_PREFIXES["payment"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        business_date=bdate,
        received_at=now,
        amount_paise=amount_paise,
        method_value=canonical_method,
        reference=payload.reference,
        kind=payload.kind.value,
        status=PaymentStatus.VALID.value,
        received_by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(payment)
    db.flush()

    write_audit(
        db,
        ctx,
        action="payment.create",
        entity_type="payment",
        entity_id=payment.id,
        after={
            "code": payment.code,
            "patient_id": payment.patient_id,
            "business_date": payment.business_date.isoformat(),
            "amount_paise": payment.amount_paise,
            "method_value": payment.method_value,
            "reference": payment.reference,
            "kind": payment.kind,
        },
        patient_id=patient.id,
    )

    if payload.kind == PaymentKind.PAYMENT:
        alloc_pairs: list[tuple[int, int]] = []
        if payload.allocations:
            for item in payload.allocations:
                amt = resolve_money_input(
                    paise=item.amount_paise,
                    rupees=item.amount_rupees,
                    field_label="Allocation amount",
                    allow_zero=False,
                    required=True,
                )
                assert amt is not None
                alloc_pairs.append((item.invoice_id, amt))
        elif payload.auto_allocate:
            issued_invs = db.scalars(
                select(Invoice)
                .where(
                    Invoice.branch_id == ctx.branch_id,
                    Invoice.patient_id == patient.id,
                    Invoice.status == InvoiceStatus.ISSUED.value,
                )
                .order_by(Invoice.issued_at.asc(), Invoice.id.asc())
            ).all()
            bal_map = _get_invoice_balance_map(db, [i.id for i in issued_invs])
            remaining = amount_paise
            for inv in issued_invs:
                if remaining <= 0:
                    break
                _tot, _paid, bal = bal_map.get(inv.id, (0, 0, 0))
                if bal > 0:
                    take = min(remaining, bal)
                    alloc_pairs.append((inv.id, take))
                    remaining -= take

        if alloc_pairs:
            _apply_payment_allocations(
                db,
                ctx,
                payment=payment,
                allocations=alloc_pairs,
                max_available=amount_paise,
            )

    db.commit()
    return _payments_to_out(db, [payment])[0]


def allocate_payment(
    db: Session,
    ctx: CurrentUser,
    payment_id: int,
    payload: PaymentAllocateRequest,
) -> PaymentOut:
    raw_pay = db.get(Payment, payment_id)
    if raw_pay is None or raw_pay.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Payment not found.")
    _acquire_patient_lock(db, raw_pay.patient_id)
    payment = db.get(Payment, payment_id)
    assert payment is not None

    if payment.status != PaymentStatus.VALID.value:
        raise AppError(status.HTTP_409_CONFLICT, "PAYMENT_REVERSED", "Reversed payments cannot be allocated.")
    if payment.kind != PaymentKind.PAYMENT.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "USE_ADVANCE_APPLY",
            "Advance deposits must be applied via advance credit application.",
        )

    unalloc = _get_payment_unallocated_map(db, [payment.id]).get(payment.id, 0)
    alloc_pairs: list[tuple[int, int]] = []
    for item in payload.allocations:
        amt = resolve_money_input(
            paise=item.amount_paise,
            rupees=item.amount_rupees,
            field_label="Allocation amount",
            allow_zero=False,
            required=True,
        )
        assert amt is not None
        alloc_pairs.append((item.invoice_id, amt))

    _apply_payment_allocations(db, ctx, payment=payment, allocations=alloc_pairs, max_available=unalloc)
    db.commit()
    return _payments_to_out(db, [payment])[0]


def reverse_payment(
    db: Session,
    ctx: CurrentUser,
    payment_id: int,
    payload: PaymentReverseRequest,
) -> PaymentOut:
    raw_pay = db.get(Payment, payment_id)
    if raw_pay is None or raw_pay.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Payment not found.")
    _acquire_patient_lock(db, raw_pay.patient_id)
    payment = db.get(Payment, payment_id)
    assert payment is not None

    if payment.status == PaymentStatus.REVERSED.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_REVERSED", "Payment is already reversed.")

    _ensure_date_not_closed(db, ctx.branch_id, payment.business_date)

    has_refund = db.scalar(select(Refund.id).where(Refund.payment_id == payment.id).limit(1))
    if has_refund is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "PAYMENT_HAS_REFUNDS",
            "Cannot reverse a payment that already has refunds linked to it.",
        )
    has_credit = db.scalar(select(CreditApplication.id).where(CreditApplication.payment_id == payment.id).limit(1))
    if has_credit is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ADVANCE_ALREADY_APPLIED",
            "Cannot reverse an advance deposit that has already been applied to invoices.",
        )

    before = {"status": payment.status, "reversed_reason": payment.reversed_reason}
    payment.status = PaymentStatus.REVERSED.value
    payment.reversed_reason = payload.reason
    payment.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="payment.reverse",
        entity_type="payment",
        entity_id=payment.id,
        before=before,
        after={"status": payment.status, "reversed_reason": payment.reversed_reason},
        patient_id=payment.patient_id,
        reason=payload.reason,
    )
    db.commit()
    return _payments_to_out(db, [payment])[0]


def apply_advance_deposit(db: Session, ctx: CurrentUser, payload: AdvanceApplyRequest) -> AdvanceApplyOut:
    _acquire_patient_lock(db, payload.patient_id)
    patient = db.get(Patient, payload.patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    inv = db.get(Invoice, payload.invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id or inv.patient_id != patient.id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found for this patient.")
    if inv.status != InvoiceStatus.ISSUED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVOICE_NOT_ISSUED", "Advance credit can only be applied to issued invoices.")

    amount_paise = resolve_money_input(
        paise=payload.amount_paise,
        rupees=payload.amount_rupees,
        field_label="Amount",
        allow_zero=False,
        required=True,
    )
    assert amount_paise is not None

    _tot, _paid, inv_bal = _get_invoice_balance_map(db, [inv.id]).get(inv.id, (0, 0, 0))
    if amount_paise > inv_bal:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALLOCATION_EXCEEDS_BALANCE",
            "Applied credit exceeds the invoice's outstanding balance.",
        )

    if payload.payment_id is not None:
        adv = db.get(Payment, payload.payment_id)
        if adv is None or adv.branch_id != ctx.branch_id or adv.patient_id != patient.id:
            raise AppError(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Advance deposit not found.")
        if adv.kind != PaymentKind.ADVANCE_DEPOSIT.value or adv.status != PaymentStatus.VALID.value:
            raise AppError(status.HTTP_409_CONFLICT, "INVALID_ADVANCE", "Selected payment is not a valid advance deposit.")
        avail = _get_payment_unallocated_map(db, [adv.id]).get(adv.id, 0)
        if amount_paise > avail:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "INSUFFICIENT_ADVANCE",
                "Requested amount exceeds available balance on the selected advance deposit.",
            )
        sources = [(adv, amount_paise)]
    else:
        deposits = db.scalars(
            select(Payment)
            .where(
                Payment.branch_id == ctx.branch_id,
                Payment.patient_id == patient.id,
                Payment.kind == PaymentKind.ADVANCE_DEPOSIT.value,
                Payment.status == PaymentStatus.VALID.value,
            )
            .order_by(Payment.received_at.asc(), Payment.id.asc())
        ).all()
        unalloc_map = _get_payment_unallocated_map(db, [d.id for d in deposits])
        total_adv = sum(unalloc_map.get(d.id, 0) for d in deposits)
        if amount_paise > total_adv:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "INSUFFICIENT_ADVANCE",
                "Requested amount exceeds patient's available advance balance.",
            )
        sources = []
        remaining = amount_paise
        for d in deposits:
            if remaining <= 0:
                break
            avail = unalloc_map.get(d.id, 0)
            if avail > 0:
                take = min(remaining, avail)
                sources.append((d, take))
                remaining -= take

    now = utc_now()
    created_outs: list[InvoiceCreditOut] = []
    for adv, take in sources:
        ca = CreditApplication(
            payment_id=adv.id,
            invoice_id=inv.id,
            amount_paise=take,
            by_staff_id=ctx.staff_id,
            at=now,
            created_by_staff_id=ctx.staff_id,
        )
        db.add(ca)
        db.flush()
        write_audit(
            db,
            ctx,
            action="credit_application.create",
            entity_type="credit_application",
            entity_id=ca.id,
            after={
                "payment_id": adv.id,
                "payment_code": adv.code,
                "invoice_id": inv.id,
                "invoice_code": inv.code,
                "amount_paise": take,
            },
            patient_id=patient.id,
            episode_id=inv.episode_id,
        )
        created_outs.append(
            InvoiceCreditOut(
                id=ca.id,
                payment_id=adv.id,
                payment_code=adv.code,
                by_staff_name=ctx.full_name,
                at=now,
                amount_paise=take,
                amount_rupees=paise_to_rupees_str(take),
            )
        )

    db.commit()
    _tot2, _paid2, new_inv_bal = _get_invoice_balance_map(db, [inv.id]).get(inv.id, (0, 0, 0))
    _dues, new_adv = _get_patient_balance_tuple(db, patient.id)
    return AdvanceApplyOut(
        credit_applications=created_outs,
        applied_paise=amount_paise,
        applied_rupees=paise_to_rupees_str(amount_paise),
        invoice_balance_paise=new_inv_bal,
        invoice_balance_rupees=paise_to_rupees_str(new_inv_bal),
        advance_held_paise=new_adv,
        advance_held_rupees=paise_to_rupees_str(new_adv),
    )


# ---- Refunds & Waivers ----


def _refunds_to_out(db: Session, refunds: list[Refund]) -> list[RefundOut]:
    if not refunds:
        return []
    pt_ids = {r.patient_id for r in refunds}
    pay_ids = {r.payment_id for r in refunds if r.payment_id is not None}
    inv_ids = {r.invoice_id for r in refunds if r.invoice_id is not None}
    staff_ids = {r.approved_by_staff_id for r in refunds}

    pt_map = {p.id: p for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()}
    pay_map = {p.id: p.code for p in db.scalars(select(Payment).where(Payment.id.in_(pay_ids))).all()} if pay_ids else {}
    inv_map = {i.id: i.code for i in db.scalars(select(Invoice).where(Invoice.id.in_(inv_ids))).all()} if inv_ids else {}
    staff_map = _staff_name_map(db, staff_ids)

    out: list[RefundOut] = []
    for r in refunds:
        pt = pt_map[r.patient_id]
        out.append(
            RefundOut(
                id=r.id,
                code=r.code,
                branch_id=r.branch_id,
                patient_id=r.patient_id,
                patient_code=pt.code,
                patient_name=pt.full_name,
                payment_id=r.payment_id,
                payment_code=pay_map.get(r.payment_id) if r.payment_id else None,
                invoice_id=r.invoice_id,
                invoice_code=inv_map.get(r.invoice_id) if r.invoice_id else None,
                amount_paise=r.amount_paise,
                amount_rupees=paise_to_rupees_str(r.amount_paise),
                reason=r.reason,
                policy_snapshot_json=r.policy_snapshot_json or {},
                approved_by_staff_id=r.approved_by_staff_id,
                approved_by_staff_name=staff_map.get(r.approved_by_staff_id, "Staff"),
                refunded_at=ensure_utc(r.refunded_at) or utc_now(),
                method_value=r.method_value,
            )
        )
    return out


def list_refunds(
    db: Session,
    ctx: CurrentUser,
    *,
    patient_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> RefundPageOut:
    stmt = select(Refund).where(Refund.branch_id == ctx.branch_id)
    if patient_id is not None:
        stmt = stmt.where(Refund.patient_id == patient_id)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Refund.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return RefundPageOut(items=_refunds_to_out(db, rows), total=total, page=page, page_size=page_size)


def create_refund(db: Session, ctx: CurrentUser, payload: RefundCreateRequest) -> RefundOut:
    _acquire_patient_lock(db, payload.patient_id)
    patient = db.get(Patient, payload.patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    local_today = branch_today_local(ctx.branch_timezone)
    _ensure_date_not_closed(db, ctx.branch_id, local_today)

    policy = get_setting(db, ctx.branch_id, "refund_policy")
    mode = policy.get("mode", "partial")
    partial_pct = int(policy.get("partial_percent", 100))
    if mode == "none":
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REFUNDS_DISABLED",
            "Refunds are disabled by the branch refund policy.",
        )

    canonical_method = _resolve_payment_method(db, payload.method_value)
    amount_paise = resolve_money_input(
        paise=payload.amount_paise,
        rupees=payload.amount_rupees,
        field_label="Refund amount",
        allow_zero=False,
        required=True,
    )
    assert amount_paise is not None

    payment: Payment | None = None
    invoice: Invoice | None = None

    if payload.payment_id is not None:
        payment = db.get(Payment, payload.payment_id)
        if payment is None or payment.branch_id != ctx.branch_id or payment.patient_id != patient.id:
            raise AppError(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Payment not found for this patient.")
        if payment.status != PaymentStatus.VALID.value:
            raise AppError(status.HTTP_409_CONFLICT, "PAYMENT_REVERSED", "Cannot refund a reversed payment.")

    if payload.invoice_id is not None:
        invoice = db.get(Invoice, payload.invoice_id)
        if invoice is None or invoice.branch_id != ctx.branch_id or invoice.patient_id != patient.id:
            raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found for this patient.")
        if invoice.status == InvoiceStatus.DRAFT.value:
            raise AppError(status.HTTP_409_CONFLICT, "INVOICE_DRAFT", "Draft invoices have no payments to refund.")

    if payment is not None:
        base_refundable_paise = _get_payment_unallocated_map(db, [payment.id]).get(payment.id, 0)
    else:
        assert invoice is not None
        _tot, paid_p, _bal = _get_invoice_balance_map(db, [invoice.id]).get(invoice.id, (0, 0, 0))
        prior_refunded = int(
            db.scalar(
                select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(
                    Refund.invoice_id == invoice.id,
                    Refund.payment_id.is_(None),
                )
            )
            or 0
        )
        base_refundable_paise = max(0, paid_p - prior_refunded)

    if base_refundable_paise <= 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "NOTHING_TO_REFUND",
            "No refundable balance remains on the selected payment or invoice.",
        )

    max_pct = 100 if mode == "full" else partial_pct
    max_allowed_paise = (base_refundable_paise * max_pct) // 100
    if amount_paise > max_allowed_paise:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REFUND_EXCEEDS_POLICY",
            f"Requested refund exceeds branch refund policy limit (maximum allowed: Rs. {paise_to_rupees_str(max_allowed_paise)}).",
        )

    snapshot = {
        "mode": mode,
        "partial_percent": partial_pct,
        "base_refundable_paise": base_refundable_paise,
        "max_allowed_paise": max_allowed_paise,
    }
    now = utc_now()
    refund = Refund(
        code=next_code(db, CODE_PREFIXES["refund"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        payment_id=payment.id if payment else None,
        invoice_id=invoice.id if invoice else None,
        amount_paise=amount_paise,
        reason=payload.reason,
        policy_snapshot_json=snapshot,
        approved_by_staff_id=ctx.staff_id,
        refunded_at=now,
        method_value=canonical_method,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(refund)
    db.flush()

    write_audit(
        db,
        ctx,
        action="refund.create",
        entity_type="refund",
        entity_id=refund.id,
        after={
            "code": refund.code,
            "patient_id": refund.patient_id,
            "payment_id": refund.payment_id,
            "invoice_id": refund.invoice_id,
            "amount_paise": refund.amount_paise,
            "method_value": refund.method_value,
            "policy_snapshot": snapshot,
            "approved_by_staff_id": refund.approved_by_staff_id,
        },
        patient_id=patient.id,
        episode_id=invoice.episode_id if invoice else None,
        reason=payload.reason,
    )
    db.commit()
    return _refunds_to_out(db, [refund])[0]


def _waivers_to_out(db: Session, waivers: list[DuesWaiver]) -> list[DuesWaiverOut]:
    if not waivers:
        return []
    ep_ids = {w.episode_id for w in waivers}
    ep_map = {e.id: e for e in db.scalars(select(Episode).where(Episode.id.in_(ep_ids))).all()}
    pt_ids = {e.patient_id for e in ep_map.values()}
    pt_map = {p.id: p for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()}
    staff_map = _staff_name_map(db, {w.approved_by_staff_id for w in waivers})

    out: list[DuesWaiverOut] = []
    for w in waivers:
        ep = ep_map[w.episode_id]
        pt = pt_map[ep.patient_id]
        out.append(
            DuesWaiverOut(
                id=w.id,
                episode_id=w.episode_id,
                episode_code=ep.code,
                patient_id=pt.id,
                patient_code=pt.code,
                patient_name=pt.full_name,
                amount_paise=w.amount_paise,
                amount_rupees=paise_to_rupees_str(w.amount_paise),
                reason=w.reason,
                approved_by_staff_id=w.approved_by_staff_id,
                approved_by_staff_name=staff_map.get(w.approved_by_staff_id, "Staff"),
                at=ensure_utc(w.at) or utc_now(),
            )
        )
    return out


def list_dues_waivers(
    db: Session,
    ctx: CurrentUser,
    *,
    patient_id: int | None = None,
    episode_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> DuesWaiverPageOut:
    stmt = (
        select(DuesWaiver)
        .join(Episode, Episode.id == DuesWaiver.episode_id)
        .where(Episode.branch_id == ctx.branch_id)
    )
    if patient_id is not None:
        stmt = stmt.where(Episode.patient_id == patient_id)
    if episode_id is not None:
        stmt = stmt.where(DuesWaiver.episode_id == episode_id)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(DuesWaiver.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return DuesWaiverPageOut(items=_waivers_to_out(db, rows), total=total, page=page, page_size=page_size)


def create_dues_waiver(db: Session, ctx: CurrentUser, payload: DuesWaiverCreateRequest) -> DuesWaiverOut:
    ep = db.get(Episode, payload.episode_id)
    if ep is None or ep.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "EPISODE_NOT_FOUND", "Episode not found.")

    _acquire_patient_lock(db, ep.patient_id)
    ep = db.get(Episode, payload.episode_id)
    assert ep is not None

    amount_paise = resolve_money_input(
        paise=payload.amount_paise,
        rupees=payload.amount_rupees,
        field_label="Waiver amount",
        allow_zero=False,
        required=True,
    )
    assert amount_paise is not None

    dues = get_patient_dues(db, ep.patient_id)
    already_waived = _get_patient_waived_paise(db, ep.patient_id)
    remaining_dues = max(0, dues - already_waived)
    if remaining_dues <= 0 or amount_paise > remaining_dues:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "WAIVER_EXCEEDS_DUES",
            f"Waiver exceeds remaining patient dues (Rs. {paise_to_rupees_str(remaining_dues)}).",
        )

    now = utc_now()
    waiver = DuesWaiver(
        episode_id=ep.id,
        amount_paise=amount_paise,
        reason=payload.reason,
        approved_by_staff_id=ctx.staff_id,
        at=now,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(waiver)
    db.flush()

    write_audit(
        db,
        ctx,
        action="dues_waiver.create",
        entity_type="dues_waiver",
        entity_id=waiver.id,
        after={
            "episode_id": ep.id,
            "episode_code": ep.code,
            "amount_paise": waiver.amount_paise,
            "approved_by_staff_id": waiver.approved_by_staff_id,
        },
        patient_id=ep.patient_id,
        episode_id=ep.id,
        reason=payload.reason,
    )
    db.commit()
    return _waivers_to_out(db, [waiver])[0]


# ---- Patient Dues & Summary ----


def list_patient_dues(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    dues_only: bool = True,
    page: int = 1,
    page_size: int = 25,
) -> PatientDuesPageOut:
    clean_q = validate_search_query(q)
    filter_sql = " AND (vpb.dues_paise > 0 OR vpb.advance_held_paise > 0)"
    if dues_only:
        filter_sql = " AND vpb.dues_paise > 0"

    search_sql = ""
    params: dict[str, Any] = {"branch_id": ctx.branch_id, "limit": page_size, "offset": (page - 1) * page_size}
    if clean_q:
        params["like"] = f"%{escape_like(clean_q)}%"
        search_sql = " AND (p.full_name LIKE :like ESCAPE '\\' OR p.code LIKE :like ESCAPE '\\' OR p.phone LIKE :like ESCAPE '\\')"

    total = int(
        db.execute(
            text(
                f"""
                SELECT COUNT(*)
                FROM patient p
                JOIN v_patient_balance vpb ON vpb.patient_id = p.id
                WHERE p.home_branch_id = :branch_id {filter_sql} {search_sql}
                """
            ),
            params,
        ).scalar_one()
        or 0
    )

    rows = db.execute(
        text(
            f"""
            SELECT p.id, p.code, p.full_name, p.phone, vpb.dues_paise, vpb.advance_held_paise
            FROM patient p
            JOIN v_patient_balance vpb ON vpb.patient_id = p.id
            WHERE p.home_branch_id = :branch_id {filter_sql} {search_sql}
            ORDER BY vpb.dues_paise DESC, p.id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).all()

    items: list[PatientDuesRowOut] = []
    for pid, pcode, pname, pphone, dues_p, adv_p in rows:
        dues_i = int(dues_p or 0)
        adv_i = int(adv_p or 0)
        waived_i = _get_patient_waived_paise(db, int(pid))
        net_i = max(0, dues_i - waived_i)
        open_cnt = int(
            db.scalar(
                select(func.count(Invoice.id)).where(
                    Invoice.patient_id == int(pid),
                    Invoice.status == InvoiceStatus.ISSUED.value,
                    text(
                        "EXISTS (SELECT 1 FROM v_invoice_balance vib WHERE vib.invoice_id = invoice.id AND vib.balance_paise > 0)"
                    ),
                )
            )
            or 0
        )
        items.append(
            PatientDuesRowOut(
                patient_id=int(pid),
                patient_code=str(pcode),
                full_name=str(pname),
                masked_phone=mask_phone(str(pphone)),
                dues_paise=dues_i,
                dues_rupees=paise_to_rupees_str(dues_i),
                advance_held_paise=adv_i,
                advance_held_rupees=paise_to_rupees_str(adv_i),
                waived_paise=waived_i,
                waived_rupees=paise_to_rupees_str(waived_i),
                net_dues_paise=net_i,
                net_dues_rupees=paise_to_rupees_str(net_i),
                open_invoice_count=open_cnt,
            )
        )
    return PatientDuesPageOut(items=items, total=total, page=page, page_size=page_size)


def get_patient_billing_summary(db: Session, ctx: CurrentUser, patient_id: int) -> PatientBillingSummaryOut:
    patient = db.get(Patient, patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    dues, adv = _get_patient_balance_tuple(db, patient.id)
    waived = _get_patient_waived_paise(db, patient.id)
    net_dues = max(0, dues - waived)

    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.branch_id == ctx.branch_id, Invoice.patient_id == patient.id)
        .order_by(Invoice.id.desc())
    ).all()
    payments = db.scalars(
        select(Payment)
        .where(Payment.branch_id == ctx.branch_id, Payment.patient_id == patient.id)
        .order_by(Payment.id.desc())
    ).all()
    refunds = db.scalars(
        select(Refund)
        .where(Refund.branch_id == ctx.branch_id, Refund.patient_id == patient.id)
        .order_by(Refund.id.desc())
    ).all()
    episodes = db.scalars(
        select(Episode)
        .where(Episode.branch_id == ctx.branch_id, Episode.patient_id == patient.id)
        .order_by(Episode.episode_no.desc())
    ).all()
    waivers = db.scalars(
        select(DuesWaiver)
        .join(Episode, Episode.id == DuesWaiver.episode_id)
        .where(Episode.patient_id == patient.id)
        .order_by(DuesWaiver.id.desc())
    ).all()

    reg_billed = (
        db.scalar(
            select(InvoiceLine.id)
            .where(
                InvoiceLine.source_type == InvoiceSourceType.REGISTRATION.value,
                InvoiceLine.source_id == patient.id,
            )
            .limit(1)
        )
        is not None
    )

    return PatientBillingSummaryOut(
        patient_id=patient.id,
        patient_code=patient.code,
        full_name=patient.full_name,
        masked_phone=mask_phone(patient.phone),
        dues_paise=dues,
        dues_rupees=paise_to_rupees_str(dues),
        advance_held_paise=adv,
        advance_held_rupees=paise_to_rupees_str(adv),
        waived_paise=waived,
        waived_rupees=paise_to_rupees_str(waived),
        net_dues_paise=net_dues,
        net_dues_rupees=paise_to_rupees_str(net_dues),
        registration_fee_billed=reg_billed,
        invoices=_invoice_list_items(db, invoices),
        payments=_payments_to_out(db, payments),
        refunds=_refunds_to_out(db, refunds),
        waivers=_waivers_to_out(db, waivers),
        episodes=[
            PatientEpisodeBriefOut(id=e.id, code=e.code, title=e.title, status=e.status)
            for e in episodes
        ],
    )


# ---- Day Close ----


def _compute_day_totals(
    db: Session,
    *,
    branch_id: int,
    branch_timezone: str,
    business_date: date,
) -> tuple[int, int, int, list[DayCloseModeSummaryOut]]:
    active_methods = db.scalars(
        select(RefItem.value)
        .where(RefItem.list_key == RefListKey.PAYMENT_METHOD.value, RefItem.is_active.is_(True))
        .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
    ).all()

    payments = db.scalars(
        select(Payment).where(
            Payment.branch_id == branch_id,
            Payment.business_date == business_date,
            Payment.status == PaymentStatus.VALID.value,
        )
    ).all()

    start_utc, end_utc = _day_utc_bounds(business_date, branch_timezone)
    refunds = db.scalars(
        select(Refund).where(
            Refund.branch_id == branch_id,
            Refund.refunded_at >= start_utc,
            Refund.refunded_at < end_utc,
        )
    ).all()

    buckets: dict[str, dict[str, int]] = {}
    ordered_keys: list[str] = []

    def _ensure_bucket(method_val: str) -> dict[str, int]:
        if method_val not in buckets:
            buckets[method_val] = {"collected": 0, "refunded": 0, "p_cnt": 0, "r_cnt": 0}
            ordered_keys.append(method_val)
        return buckets[method_val]

    for m in active_methods:
        _ensure_bucket(m)
    for p in payments:
        b = _ensure_bucket(p.method_value)
        b["collected"] += p.amount_paise
        b["p_cnt"] += 1
    for r in refunds:
        b = _ensure_bucket(r.method_value)
        b["refunded"] += r.amount_paise
        b["r_cnt"] += 1

    modes: list[DayCloseModeSummaryOut] = []
    cash_net = 0
    total_collected = 0
    total_refunded = 0
    for m in ordered_keys:
        b = buckets[m]
        net = b["collected"] - b["refunded"]
        total_collected += b["collected"]
        total_refunded += b["refunded"]
        if m.strip().lower() == "cash":
            cash_net += net
        modes.append(
            DayCloseModeSummaryOut(
                method_value=m,
                collected_paise=b["collected"],
                collected_rupees=paise_to_rupees_str(b["collected"]),
                refunded_paise=b["refunded"],
                refunded_rupees=paise_to_rupees_str(b["refunded"]),
                net_paise=net,
                net_rupees=signed_paise_to_rupees_str(net),
                payment_count=b["p_cnt"],
                refund_count=b["r_cnt"],
            )
        )

    expected_cash = max(0, cash_net)
    return expected_cash, total_collected, total_refunded, modes


def _day_close_to_out(db: Session, dc: DayClose) -> DayCloseRecordOut:
    staff_ids = {dc.closed_by_staff_id}
    if dc.reopened_by_staff_id:
        staff_ids.add(dc.reopened_by_staff_id)
    staff_map = _staff_name_map(db, staff_ids)
    return DayCloseRecordOut(
        id=dc.id,
        branch_id=dc.branch_id,
        business_date=dc.business_date,
        expected_cash_paise=dc.expected_cash_paise,
        expected_cash_rupees=paise_to_rupees_str(dc.expected_cash_paise),
        counted_cash_paise=dc.counted_cash_paise,
        counted_cash_rupees=paise_to_rupees_str(dc.counted_cash_paise),
        variance_paise=dc.variance_paise,
        variance_rupees=signed_paise_to_rupees_str(dc.variance_paise),
        variance_reason=dc.variance_reason,
        status=dc.status,
        closed_by_staff_id=dc.closed_by_staff_id,
        closed_by_staff_name=staff_map.get(dc.closed_by_staff_id, "Staff"),
        closed_at=ensure_utc(dc.closed_at) or utc_now(),
        reopened_by_staff_id=dc.reopened_by_staff_id,
        reopened_by_staff_name=staff_map.get(dc.reopened_by_staff_id) if dc.reopened_by_staff_id else None,
        reopened_at=ensure_utc(dc.reopened_at),
        reopen_reason=dc.reopen_reason,
    )


def get_day_close_preview(
    db: Session,
    ctx: CurrentUser,
    *,
    business_date: date | None = None,
) -> DayClosePreviewOut:
    bdate = business_date or branch_today_local(ctx.branch_timezone)
    expected_cash, total_collected, total_refunded, modes = _compute_day_totals(
        db,
        branch_id=ctx.branch_id,
        branch_timezone=ctx.branch_timezone,
        business_date=bdate,
    )
    record = db.scalar(
        select(DayClose).where(
            DayClose.branch_id == ctx.branch_id,
            DayClose.business_date == bdate,
        )
    )
    history_rows = db.scalars(
        select(DayClose)
        .where(DayClose.branch_id == ctx.branch_id)
        .order_by(DayClose.business_date.desc())
        .limit(30)
    ).all()
    status_str: str = record.status if record is not None else "open"
    return DayClosePreviewOut(
        business_date=bdate,
        status=status_str,  # type: ignore[arg-type]
        expected_cash_paise=expected_cash,
        expected_cash_rupees=paise_to_rupees_str(expected_cash),
        total_collected_paise=total_collected,
        total_collected_rupees=paise_to_rupees_str(total_collected),
        total_refunded_paise=total_refunded,
        total_refunded_rupees=paise_to_rupees_str(total_refunded),
        mode_totals=modes,
        record=_day_close_to_out(db, record) if record else None,
        history=[_day_close_to_out(db, h) for h in history_rows],
    )


def close_business_day(db: Session, ctx: CurrentUser, payload: DayCloseCreateRequest) -> DayCloseRecordOut:
    _acquire_branch_lock(db, ctx.branch_id)
    local_today = branch_today_local(ctx.branch_timezone)
    bdate = payload.business_date or local_today
    if bdate > local_today:
        raise FieldValidationError({"business_date": "Cannot close a future business date."})

    counted_cash_paise = resolve_money_input(
        paise=payload.counted_cash_paise,
        rupees=payload.counted_cash_rupees,
        field_label="Counted cash",
        allow_zero=True,
        required=True,
    )
    assert counted_cash_paise is not None

    existing = db.scalar(
        select(DayClose).where(
            DayClose.branch_id == ctx.branch_id,
            DayClose.business_date == bdate,
        )
    )
    if existing is not None and existing.status == DayCloseStatus.CLOSED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_CLOSED",
            f"Business date {bdate.isoformat()} is already closed.",
        )

    expected_cash_paise, _tc, _tr, _modes = _compute_day_totals(
        db,
        branch_id=ctx.branch_id,
        branch_timezone=ctx.branch_timezone,
        business_date=bdate,
    )
    variance_paise = counted_cash_paise - expected_cash_paise
    if variance_paise != 0 and not payload.variance_reason:
        raise FieldValidationError({"variance_reason": "Please enter a reason when counted cash differs from expected cash."})

    now = utc_now()
    if existing is None:
        dc = DayClose(
            branch_id=ctx.branch_id,
            business_date=bdate,
            expected_cash_paise=expected_cash_paise,
            counted_cash_paise=counted_cash_paise,
            variance_paise=variance_paise,
            variance_reason=payload.variance_reason,
            closed_by_staff_id=ctx.staff_id,
            closed_at=now,
            status=DayCloseStatus.CLOSED.value,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(dc)
        db.flush()
        before_snap = None
    else:
        before_snap = {
            "status": existing.status,
            "expected_cash_paise": existing.expected_cash_paise,
            "counted_cash_paise": existing.counted_cash_paise,
            "variance_paise": existing.variance_paise,
            "variance_reason": existing.variance_reason,
            "closed_by_staff_id": existing.closed_by_staff_id,
            "closed_at": ensure_utc(existing.closed_at).isoformat() if existing.closed_at else None,
        }
        existing.expected_cash_paise = expected_cash_paise
        existing.counted_cash_paise = counted_cash_paise
        existing.variance_paise = variance_paise
        existing.variance_reason = payload.variance_reason
        existing.closed_by_staff_id = ctx.staff_id
        existing.closed_at = now
        existing.status = DayCloseStatus.CLOSED.value
        existing.updated_by_staff_id = ctx.staff_id
        dc = existing
        db.flush()

    write_audit(
        db,
        ctx,
        action="day_close.close",
        entity_type="day_close",
        entity_id=dc.id,
        before=before_snap,
        after={
            "business_date": dc.business_date.isoformat(),
            "expected_cash_paise": dc.expected_cash_paise,
            "counted_cash_paise": dc.counted_cash_paise,
            "variance_paise": dc.variance_paise,
            "variance_reason": dc.variance_reason,
            "status": dc.status,
        },
        reason=dc.variance_reason,
    )
    db.commit()
    return _day_close_to_out(db, dc)


def reopen_business_day(
    db: Session,
    ctx: CurrentUser,
    day_close_id: int,
    payload: DayCloseReopenRequest,
) -> DayCloseRecordOut:
    dc = db.get(DayClose, day_close_id)
    if dc is None or dc.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "DAY_CLOSE_NOT_FOUND", "Day close record not found.")
    if dc.status != DayCloseStatus.CLOSED.value:
        raise AppError(status.HTTP_409_CONFLICT, "NOT_CLOSED", "Only closed business dates can be reopened.")

    before = {
        "business_date": dc.business_date.isoformat(),
        "status": dc.status,
        "expected_cash_paise": dc.expected_cash_paise,
        "counted_cash_paise": dc.counted_cash_paise,
        "variance_paise": dc.variance_paise,
        "variance_reason": dc.variance_reason,
        "closed_by_staff_id": dc.closed_by_staff_id,
        "closed_at": ensure_utc(dc.closed_at).isoformat() if dc.closed_at else None,
    }
    now = utc_now()
    dc.status = DayCloseStatus.REOPENED.value
    dc.reopened_by_staff_id = ctx.staff_id
    dc.reopened_at = now
    dc.reopen_reason = payload.reason
    dc.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="day_close.reopen",
        entity_type="day_close",
        entity_id=dc.id,
        before=before,
        after={
            "status": dc.status,
            "reopened_by_staff_id": dc.reopened_by_staff_id,
            "reopened_at": now.isoformat(),
            "reopen_reason": dc.reopen_reason,
        },
        reason=payload.reason,
    )
    db.commit()
    return _day_close_to_out(db, dc)


# ---- Receipts ----


def _branch_print_context(db: Session, branch_id: int) -> dict[str, Any]:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "BRANCH_NOT_FOUND", "Branch not found.")
    return {
        "branch_name": branch.name,
        "branch_address": branch.address,
        "branch_phone": branch.phone,
        "branch_email": branch.email,
        "print_prefix": str(get_setting(db, branch_id, "print_prefix") or ""),
        "letterhead_lines": list(get_setting(db, branch_id, "print_letterhead_lines") or []),
        "receipt_footer": str(get_setting(db, branch_id, "print_receipt_footer") or ""),
        "logo_document_id": get_setting(db, branch_id, "print_logo_document_id"),
    }


def get_payment_receipt(db: Session, ctx: CurrentUser, payment_id: int) -> ReceiptOut:
    payment = db.get(Payment, payment_id)
    if payment is None or payment.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Payment not found.")
    patient = db.get(Patient, payment.patient_id)
    assert patient is not None
    staff = db.get(Staff, payment.received_by_staff_id)
    print_ctx = _branch_print_context(db, ctx.branch_id)

    alloc_rows = db.execute(
        select(PaymentAllocation, Invoice.code)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.payment_id == payment.id)
        .order_by(PaymentAllocation.id.asc())
    ).all()
    is_adv = payment.kind == PaymentKind.ADVANCE_DEPOSIT.value
    return ReceiptOut(
        receipt_kind="advance_deposit" if is_adv else "payment",
        code=payment.code,
        title="Advance Deposit Receipt" if is_adv else "Payment Receipt",
        status=payment.status,
        issued_at=ensure_utc(payment.received_at) or utc_now(),
        business_date=payment.business_date,
        **print_ctx,
        patient_code=patient.code,
        patient_name=patient.full_name,
        patient_phone=patient.phone,
        method_value=payment.method_value,
        reference=payment.reference,
        amount_paise=payment.amount_paise,
        amount_rupees=paise_to_rupees_str(payment.amount_paise),
        staff_name=staff.full_name if staff else "Staff",
        reason=payment.reversed_reason,
        allocations=[
            ReceiptAllocationOut(invoice_code=inv_code, amount_rupees=paise_to_rupees_str(pa.amount_paise))
            for pa, inv_code in alloc_rows
        ],
    )


def get_invoice_receipt(db: Session, ctx: CurrentUser, invoice_id: int) -> ReceiptOut:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    patient = db.get(Patient, inv.patient_id) if inv.patient_id else None
    staff = db.get(Staff, inv.updated_by_staff_id or inv.created_by_staff_id) if (inv.updated_by_staff_id or inv.created_by_staff_id) else None
    print_ctx = _branch_print_context(db, ctx.branch_id)

    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == inv.id).order_by(InvoiceLine.id.asc())
    ).all()
    total_p, paid_p, bal_p = _get_invoice_balance_map(db, [inv.id]).get(inv.id, (0, 0, 0))

    return ReceiptOut(
        receipt_kind="invoice",
        code=inv.code,
        title="Tax / Service Invoice" if any(ln.tax_paise > 0 for ln in lines) else "Invoice",
        status=inv.status,
        issued_at=ensure_utc(inv.issued_at or inv.created_at) or utc_now(),
        **print_ctx,
        patient_code=patient.code if patient else None,
        patient_name=patient.full_name if patient else (inv.walk_in_name or "Walk-in"),
        patient_phone=patient.phone if patient else None,
        amount_paise=total_p,
        amount_rupees=paise_to_rupees_str(total_p),
        paid_paise=paid_p,
        paid_rupees=paise_to_rupees_str(paid_p),
        balance_paise=bal_p,
        balance_rupees=paise_to_rupees_str(bal_p),
        staff_name=staff.full_name if staff else "Staff",
        reason=inv.void_reason,
        lines=[
            ReceiptLineOut(
                description=ln.description,
                qty=ln.qty,
                unit_price_rupees=paise_to_rupees_str(ln.unit_price_paise),
                tax_basis_points=ln.tax_basis_points,
                tax_rupees=paise_to_rupees_str(ln.tax_paise),
                line_total_rupees=paise_to_rupees_str(ln.line_total_paise),
            )
            for ln in lines
        ],
    )


def get_refund_receipt(db: Session, ctx: CurrentUser, refund_id: int) -> ReceiptOut:
    refund = db.get(Refund, refund_id)
    if refund is None or refund.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "REFUND_NOT_FOUND", "Refund not found.")
    patient = db.get(Patient, refund.patient_id)
    assert patient is not None
    staff = db.get(Staff, refund.approved_by_staff_id)
    print_ctx = _branch_print_context(db, ctx.branch_id)

    return ReceiptOut(
        receipt_kind="refund",
        code=refund.code,
        title="Refund Receipt",
        status="approved",
        issued_at=ensure_utc(refund.refunded_at) or utc_now(),
        **print_ctx,
        patient_code=patient.code,
        patient_name=patient.full_name,
        patient_phone=patient.phone,
        method_value=refund.method_value,
        amount_paise=refund.amount_paise,
        amount_rupees=paise_to_rupees_str(refund.amount_paise),
        staff_name=staff.full_name if staff else "Staff",
        reason=refund.reason,
    )
