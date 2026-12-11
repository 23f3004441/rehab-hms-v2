"""Billing B-1 service: billable items, invoice preview/draft/issue/void, credit notes, service master, reads."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core import config as config_mod
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.permissions import CurrentUser, build_user_context
from app.core.scope import visible_entity_filter
from app.core.security import verify_password
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError, escape_like
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import (
    CorporateAccount,
    CreditApplication,
    CreditNote,
    Invoice,
    InvoiceLine,
    InvoiceWaiver,
    PackageSessionUse,
    Payment,
    PaymentAllocation,
)
from app.models.catalogues import ServiceItem, ServiceRate
from app.models.clinical import Appointment
from app.models.enums import AppointmentStatus, InvoiceKind, InvoiceStatus
from app.models.foundation import AuditLog, Branch, Department, RefItem, Staff, StaffBranch, UserAccount
from app.models.patients import Patient
from app.schemas.billing import (
    BillItemIn,
    CreditNoteCreateRequest,
    InvoiceCreateRequest,
    InvoiceIssueRequest,
    InvoicePreviewRequest,
    InvoiceVoidRequest,
    ServiceUpsertRequest,
)
from app.services import billing_interface
from app.services.billing_math import compute_line, discount_needs_approval, percent_discount_paise
from app.services.rate_service import ResolvedRate, resolve_rate

BILLABLE_STATUSES = (
    AppointmentStatus.ARRIVED.value,
    AppointmentStatus.IN_PROGRESS.value,
    AppointmentStatus.COMPLETED.value,
)
# appointment kind -> (invoice source_type, service_item kind)
KIND_MAP: dict[str, tuple[str, str]] = {
    "assessment": ("consultation", "consultation"),
    "reconsultation": ("consultation", "consultation"),
    "follow_up": ("consultation", "follow_up"),
    "session": ("session", "session"),
    "home_visit": ("session", "session"),
}
APPOINTMENT_SOURCE_TYPES = ("consultation", "session")


@dataclass
class BillableItem:
    source_type: str
    source_id: int
    service: ServiceItem
    description: str
    service_date: date
    department_id: int | None
    therapist_staff_id: int | None
    episode_id: int | None
    appointment_code: str | None
    appointment_kind: str | None
    rate: ResolvedRate

    @property
    def key(self) -> str:
        return f"{self.source_type}:{self.source_id}"

    @property
    def tax_basis_points(self) -> int:
        return self.service.tax_basis_points if self.service.tax_enabled else 0


def _err(code_status: int, code: str, message: str, **extra: Any) -> AppError:
    return AppError(code_status, code, message, extra=extra or None)


# --------------------------------------------------------------------------- approvals


APPROVER_MAX_FAILURES = 5
APPROVER_WINDOW = timedelta(minutes=10)


def _recent_failures(db: Session, *, staff_id: int | None, username: str | None, now: datetime) -> list[datetime]:
    stmt = select(AuditLog.at).where(AuditLog.action == "approver.check_failed", AuditLog.at >= now - APPROVER_WINDOW - timedelta(minutes=1))
    if staff_id is not None:
        stmt = stmt.where(AuditLog.staff_id == staff_id)
    if username is not None:
        stmt = stmt.where(AuditLog.reason == f"username:{username}")
    times = [ensure_utc(t) for t in db.scalars(stmt).all()]
    return [t for t in times if t > now - APPROVER_WINDOW]


def _locked_error(latest: datetime, now: datetime) -> AppError:
    remaining = max(1, int(((latest + APPROVER_WINDOW) - now).total_seconds() // 60) + 1)
    return _err(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "APPROVER_LOCKED",
        f"Too many wrong approver entries. Please wait about {remaining} minute(s) before trying again.",
        retry_after_minutes=remaining,
    )


def resolve_approver(db: Session, ctx: CurrentUser, key: str | tuple[str, ...], approver: Any) -> int | None:
    """Return the approving staff id, or None when no approval is available yet.

    A user who holds an approval key approves for themselves. Otherwise an approver may confirm with their own
    username and password. A wrong name, password or missing approval right is refused with APPROVER_INVALID.
    5 wrong entries within 10 minutes (by the same user, or against the same approver name) lock the flow for
    10 minutes (APPROVER_LOCKED, HTTP 429). Callers must call this before making any other write: a failed
    check rolls back the open transaction so the failure record can be committed on its own.
    """
    keys = (key,) if isinstance(key, str) else tuple(key)
    if any(ctx.has_approval(k) for k in keys):
        return ctx.staff_id
    if approver is None:
        return None
    now = config_mod.utc_now()
    uname = approver.username.strip().lower()
    by_user = _recent_failures(db, staff_id=ctx.staff_id, username=None, now=now)
    by_name = _recent_failures(db, staff_id=None, username=uname, now=now)
    for hits in (by_user, by_name):
        if len(hits) >= APPROVER_MAX_FAILURES:
            raise _locked_error(max(hits), now)

    invalid = _err(status.HTTP_403_FORBIDDEN, "APPROVER_INVALID", "The approver name, password or approval right is not valid.")

    def fail() -> AppError:
        db.rollback()
        write_audit(db, ctx, action="approver.check_failed", entity_type="approver_check", reason=f"username:{uname}")
        total_user = len(by_user) + 1
        total_name = len(by_name) + 1
        if total_user >= APPROVER_MAX_FAILURES or total_name >= APPROVER_MAX_FAILURES:
            write_audit(db, ctx, action="approver.locked", entity_type="approver_check", reason=f"username:{uname}")
        db.commit()
        if total_user >= APPROVER_MAX_FAILURES or total_name >= APPROVER_MAX_FAILURES:
            return _locked_error(now, now)
        return invalid

    account = db.scalar(select(UserAccount).where(func.lower(UserAccount.username) == uname))
    if account is None or not account.is_active or not verify_password(account.password_hash, approver.password):
        raise fail()
    staff = db.get(Staff, account.staff_id)
    if staff is None or staff.status != "active":
        raise fail()
    in_branch = db.scalar(
        select(StaffBranch.staff_id).where(StaffBranch.staff_id == staff.id, StaffBranch.branch_id == ctx.branch_id)
    )
    if in_branch is None:
        raise fail()
    approver_ctx = build_user_context(db, session_id=0, account=account, staff=staff)
    if not any(approver_ctx.has_approval(k) for k in keys):
        raise fail()
    return staff.id


# --------------------------------------------------------------------------- helpers


def _local_date(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _today(ctx: CurrentUser) -> date:
    return config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _patient_or_404(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    return patient


def _active_service(db: Session, ctx: CurrentUser, kind: str) -> ServiceItem | None:
    return db.scalar(
        select(ServiceItem).where(
            ServiceItem.branch_id == ctx.branch_id,
            ServiceItem.kind == kind,
            ServiceItem.is_active.is_(True),
            ServiceItem.ward_type_value.is_(None),
        )
    )


def _billed_sources(db: Session, source_type: str, source_ids: list[int]) -> set[int]:
    if not source_ids:
        return set()
    return set(
        db.scalars(
            select(InvoiceLine.source_id).where(
                InvoiceLine.source_type == source_type, InvoiceLine.source_id.in_(source_ids)
            )
        ).all()
    )


def _package_covered(db: Session, appointment_ids: list[int]) -> set[int]:
    if not appointment_ids:
        return set()
    return set(
        db.scalars(
            select(PackageSessionUse.appointment_id).where(
                PackageSessionUse.appointment_id.in_(appointment_ids), PackageSessionUse.status == "used"
            )
        ).all()
    )


def _corporate_for(db: Session, patient: Patient, bill_to: str | None) -> int | None:
    """Corporate account an invoice is billed to: the patient's linked active account unless billed to the patient."""
    if patient.corporate_account_id is None or bill_to == "patient":
        return None
    acct = db.get(CorporateAccount, patient.corporate_account_id)
    return acct.id if acct is not None and acct.status == "active" else None


def _build_item(
    db: Session, ctx: CurrentUser, appt: Appointment, service: ServiceItem, source_type: str, corporate_id: int | None = None
) -> BillableItem:
    staff = db.get(Staff, appt.staff_id)
    dept_id = staff.department_id if staff is not None else None
    svc_date = _local_date(ctx, appt.starts_at)
    rate = resolve_rate(
        db, service, svc_date, branch_id=ctx.branch_id, department_id=dept_id, therapist_staff_id=appt.staff_id,
        corporate_account_id=corporate_id,
    )
    return BillableItem(
        source_type=source_type,
        source_id=appt.id,
        service=service,
        description=f"{service.name} ({appt.code}, {svc_date.isoformat()})",
        service_date=svc_date,
        department_id=dept_id,
        therapist_staff_id=appt.staff_id,
        episode_id=appt.episode_id,
        appointment_code=appt.code,
        appointment_kind=appt.kind,
        rate=rate,
    )


def list_billable_items(db: Session, ctx: CurrentUser, patient_id: int) -> dict:
    """Items that can be billed now. Booking alone never makes an item billable."""
    from app.services import package_service

    patient = _patient_or_404(db, patient_id)
    package_service.sync_patient_packages(db, ctx, patient_id)
    corporate_id = _corporate_for(db, patient, None)
    appts = db.scalars(
        select(Appointment)
        .where(
            Appointment.patient_id == patient_id,
            Appointment.branch_id == ctx.branch_id,
            Appointment.status.in_(BILLABLE_STATUSES),
            Appointment.kind.in_(tuple(KIND_MAP)),
        )
        .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
    ).all()
    ids = [a.id for a in appts]
    billed = {t: _billed_sources(db, t, ids) for t in APPOINTMENT_SOURCE_TYPES}
    covered = _package_covered(db, ids)
    items: list[dict] = []
    missing: list[dict] = []
    for appt in appts:
        source_type, svc_kind = KIND_MAP[appt.kind]
        if appt.id in billed[source_type] or appt.id in covered:
            continue
        service = _active_service(db, ctx, svc_kind)
        if service is None:
            missing.append(
                {"source_type": source_type, "source_id": appt.id, "appointment_code": appt.code, "service_kind": svc_kind}
            )
            continue
        if package_service.covering_purchase(db, ctx, appt, service) is not None:
            continue  # a package will cover this visit; it is never billed as a single session
        items.append(_item_out(_build_item(db, ctx, appt, service, source_type, corporate_id)))
    reg = _active_service(db, ctx, "registration")
    if reg is not None and not _billed_sources(db, "registration", [patient.id]):
        reg_date = _today(ctx)
        rate = resolve_rate(db, reg, reg_date, branch_id=ctx.branch_id)
        items.insert(
            0,
            _item_out(BillableItem("registration", patient.id, reg, reg.name, reg_date, None, None, None, None, None, rate)),
        )
    return {
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name},
        "items": items,
        "missing_service": missing,
    }


def _item_out(item: BillableItem) -> dict:
    return {
        "key": item.key,
        "source_type": item.source_type,
        "source_id": item.source_id,
        "description": item.description,
        "service_item_id": item.service.id,
        "service_name": item.service.name,
        "appointment_code": item.appointment_code,
        "appointment_kind": item.appointment_kind,
        "service_date": item.service_date.isoformat(),
        "department_id": item.department_id,
        "therapist_staff_id": item.therapist_staff_id,
        "qty": 1,
        "unit_price_paise": item.rate.price_paise,
        "rate_source": item.rate.source,
        "tax_basis_points": item.tax_basis_points,
    }


def _require_item(
    db: Session, ctx: CurrentUser, patient: Patient, ref: BillItemIn, corporate_id: int | None = None
) -> BillableItem:
    def not_billable(why: str) -> AppError:
        return _err(status.HTTP_409_CONFLICT, "ITEM_NOT_BILLABLE", why, source_type=ref.source_type, source_id=ref.source_id)

    if ref.source_type == "registration":
        if ref.source_id != patient.id:
            raise not_billable("This registration fee does not belong to the selected patient.")
        service = _active_service(db, ctx, "registration")
        if service is None:
            raise not_billable("No registration fee is set up. Ask an administrator to add the service.")
        if _billed_sources(db, "registration", [patient.id]):
            raise not_billable("The registration fee has already been billed.")
        rate = resolve_rate(db, service, _today(ctx), branch_id=ctx.branch_id)
        return BillableItem("registration", patient.id, service, service.name, _today(ctx), None, None, None, None, None, rate)

    appt = db.scalar(
        select(Appointment).where(
            Appointment.id == ref.source_id, Appointment.patient_id == patient.id, Appointment.branch_id == ctx.branch_id
        )
    )
    if appt is None:
        raise not_billable("That appointment was not found for this patient.")
    if appt.status not in BILLABLE_STATUSES:
        raise not_billable("Only appointments that have arrived, are in progress or are completed can be billed.")
    mapped = KIND_MAP.get(appt.kind)
    if mapped is None or mapped[0] != ref.source_type:
        raise not_billable("This appointment cannot be billed as that type of item.")
    if _billed_sources(db, ref.source_type, [appt.id]):
        raise not_billable("This item has already been billed.")
    if _package_covered(db, [appt.id]):
        raise not_billable("This session is covered by a package and must not be billed again.")
    service = _active_service(db, ctx, mapped[1])
    if service is None:
        raise not_billable("No active price is set for this service. Ask an administrator to add it.")
    from app.services import package_service

    if package_service.covering_purchase(db, ctx, appt, service) is not None:
        raise not_billable("This visit is covered by a package and must not be billed again.")
    return _build_item(db, ctx, appt, service, ref.source_type, corporate_id)


# --------------------------------------------------------------------------- computation


def _compute_lines(
    db: Session, ctx: CurrentUser, patient: Patient, refs: list[BillItemIn], corporate_id: int | None = None
) -> tuple[list[dict], dict, list[int]]:
    seen: set[str] = set()
    threshold = int(get_setting(db, ctx.branch_id, "discount_approval_threshold_percent"))
    reason_values = set(
        db.scalars(select(RefItem.value).where(RefItem.list_key == "discount_reason", RefItem.is_active.is_(True))).all()
    )
    lines: list[dict] = []
    needing: list[int] = []
    for idx, ref in enumerate(refs):
        item = _require_item(db, ctx, patient, ref, corporate_id)
        if item.key in seen:
            raise _err(
                status.HTTP_409_CONFLICT, "ITEM_NOT_BILLABLE", "The same item was listed twice.",
                source_type=ref.source_type, source_id=ref.source_id,
            )
        seen.add(item.key)
        gross = item.rate.price_paise
        d_type = d_value = d_reason = None
        d_paise = 0
        if ref.discount is not None:
            if ref.discount.reason_value not in reason_values:
                raise FieldValidationError({f"items.{idx}.discount.reason_value": "Pick a discount reason from the list."})
            d_type = ref.discount.type
            d_reason = ref.discount.reason_value
            if d_type == "percent":
                d_value = ref.discount.basis_points()
                d_paise = percent_discount_paise(gross, d_value)
            else:
                d_value = ref.discount.fixed_paise()
                d_paise = d_value
            if d_paise > gross:
                raise FieldValidationError({f"items.{idx}.discount": "The discount cannot be more than the line amount."})
        amounts = compute_line(1, gross, item.tax_basis_points, d_paise)
        needs = discount_needs_approval(d_paise, gross, threshold)
        if needs:
            needing.append(idx)
        lines.append(
            {
                "item": item,
                "discount_type": d_type,
                "discount_value": d_value,
                "discount_reason_value": d_reason,
                "amounts": amounts,
                "needs_approval": needs,
            }
        )
    totals = {
        "subtotal_paise": sum(ln["amounts"].gross_paise for ln in lines),
        "discount_paise": sum(ln["amounts"].discount_paise for ln in lines),
        "tax_paise": sum(ln["amounts"].tax_paise for ln in lines),
        "total_paise": sum(ln["amounts"].total_paise for ln in lines),
    }
    return lines, totals, needing


def _preview_line_out(ln: dict) -> dict:
    item: BillableItem = ln["item"]
    a = ln["amounts"]
    out = _item_out(item)
    out.update(
        {
            "gross_paise": a.gross_paise,
            "discount_type": ln["discount_type"],
            "discount_value": ln["discount_value"],
            "discount_paise": a.discount_paise,
            "discount_reason_value": ln["discount_reason_value"],
            "taxable_paise": a.taxable_paise,
            "tax_paise": a.tax_paise,
            "line_total_paise": a.total_paise,
            "needs_approval": ln["needs_approval"],
        }
    )
    return out


def preview_invoice(db: Session, ctx: CurrentUser, payload: InvoicePreviewRequest) -> dict:
    """Server-computed totals for the chosen items. Screens must display these and never add money."""
    patient = _patient_or_404(db, payload.patient_id)
    corporate_id = _corporate_for(db, patient, payload.bill_to)
    lines, totals, needing = _compute_lines(db, ctx, patient, payload.items, corporate_id)
    threshold = int(get_setting(db, ctx.branch_id, "discount_approval_threshold_percent"))
    return {
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name},
        "corporate_account_id": corporate_id,
        "lines": [_preview_line_out(ln) for ln in lines],
        "totals": totals,
        "approval": {
            "required": bool(needing),
            "threshold_percent": threshold,
            "can_self_approve": ctx.has_approval("approve.discount"),
            "line_indexes": needing,
        },
    }


# --------------------------------------------------------------------------- invoice lifecycle


def create_draft_invoice(db: Session, ctx: CurrentUser, payload: InvoiceCreateRequest) -> dict:
    patient = _patient_or_404(db, payload.patient_id)
    corporate_id = _corporate_for(db, patient, payload.bill_to)
    lines, _totals, needing = _compute_lines(db, ctx, patient, payload.items, corporate_id)
    approver_id: int | None = None
    if needing:
        approver_id = resolve_approver(db, ctx, "approve.discount", payload.approver)
        if approver_id is None:
            raise _err(
                status.HTTP_409_CONFLICT,
                "DISCOUNT_APPROVAL_REQUIRED",
                "This discount needs approval. An approver must confirm it.",
                line_indexes=needing,
            )
    episodes = {ln["item"].episode_id for ln in lines if ln["item"].episode_id is not None}
    invoice = Invoice(
        code=next_code(db, CODE_PREFIXES["invoice"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        episode_id=next(iter(episodes)) if len(episodes) == 1 else None,
        kind=InvoiceKind.CLINICAL.value,
        status=InvoiceStatus.DRAFT.value,
        corporate_account_id=corporate_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(invoice)
    db.flush()  # becomes the newest draft, so add_invoice_line appends to it
    write_audit(
        db, ctx, action="invoice.create", entity_type="invoice", entity_id=invoice.id,
        after={"code": invoice.code, "status": invoice.status}, patient_id=patient.id, episode_id=invoice.episode_id,
    )
    now = config_mod.utc_now()
    for ln in lines:
        item: BillableItem = ln["item"]
        line_id = billing_interface.add_invoice_line(
            db,
            ctx,
            patient_id=patient.id,
            episode_id=item.episode_id,
            source_type=item.source_type,  # type: ignore[arg-type]
            source_id=item.source_id,
            description=item.description,
            qty=1,
            unit_price_paise=item.rate.price_paise,
            tax_basis_points=item.tax_basis_points,
        )
        row = db.get(InvoiceLine, line_id)
        assert row is not None
        a = ln["amounts"]
        row.list_price_paise = item.rate.price_paise
        row.discount_type = ln["discount_type"]
        row.discount_value = ln["discount_value"]
        row.discount_paise = a.discount_paise
        row.discount_reason_value = ln["discount_reason_value"]
        if a.discount_paise > 0:
            row.discount_approved_by_staff_id = approver_id
            row.discount_approved_at = now
        row.service_date = item.service_date
        row.department_id = item.department_id
        row.therapist_staff_id = item.therapist_staff_id
        row.tax_paise = a.tax_paise
        row.line_total_paise = a.total_paise
        db.flush()
        if a.discount_paise > 0:
            write_audit(
                db, ctx, action="invoice_line.discount", entity_type="invoice_line", entity_id=line_id,
                after={
                    "discount_type": row.discount_type, "discount_value": row.discount_value,
                    "discount_paise": a.discount_paise, "reason": row.discount_reason_value,
                    "approved_by_staff_id": approver_id,
                },
                patient_id=patient.id, reason=row.discount_reason_value,
            )
    db.flush()
    return get_invoice_detail(db, ctx, invoice.id)


def _get_invoice(db: Session, ctx: CurrentUser, invoice_id: int) -> Invoice:
    inv = db.scalar(
        select(Invoice).where(
            Invoice.id == invoice_id, Invoice.branch_id == ctx.branch_id, visible_entity_filter("invoice", ctx)
        )
    )
    if inv is None:
        raise _err(status.HTTP_404_NOT_FOUND, "INVOICE_NOT_FOUND", "Invoice not found.")
    return inv


def _snap(db: Session, inv: Invoice) -> dict:
    row = db.execute(
        text("SELECT total_paise, paid_paise, credit_paise, balance_paise, waived_paise FROM v_invoice_balance WHERE invoice_id = :i"),
        {"i": inv.id},
    ).one()
    return {
        "status": inv.status,
        "total_paise": row[0],
        "paid_paise": row[1],
        "credit_paise": row[2],
        "balance_paise": row[3],
        "waived_paise": row[4],
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
    }


def issue_invoice(db: Session, ctx: CurrentUser, invoice_id: int, payload: InvoiceIssueRequest) -> dict:
    inv = _get_invoice(db, ctx, invoice_id)
    if inv.status != InvoiceStatus.DRAFT.value:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_NOT_DRAFT", "Only a draft invoice can be issued.")
    count = db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.invoice_id == inv.id))
    if not count:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_EMPTY", "An invoice needs at least one line.")
    today = _today(ctx)
    credit_days = 0
    if inv.corporate_account_id is not None:
        corp = db.get(CorporateAccount, inv.corporate_account_id)
        credit_days = corp.credit_period_days if corp is not None else 0
    due = payload.due_date or (today + timedelta(days=credit_days))
    if due < today:
        raise FieldValidationError({"due_date": "The due date cannot be in the past."})
    before = _snap(db, inv)
    inv.status = InvoiceStatus.ISSUED.value
    inv.issued_at = config_mod.utc_now()
    inv.due_date = due
    inv.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="invoice.issue", entity_type="invoice", entity_id=inv.id, before=before, after=_snap(db, inv),
        patient_id=inv.patient_id, episode_id=inv.episode_id,
    )
    from app.services import package_service

    package_service.activate_for_invoice(db, ctx, inv)
    return get_invoice_detail(db, ctx, inv.id)


def void_invoice(db: Session, ctx: CurrentUser, invoice_id: int, payload: InvoiceVoidRequest) -> dict:
    """Void keeps the record, needs a reason, and releases the billed items so they can be billed again."""
    inv = _get_invoice(db, ctx, invoice_id)
    if inv.status == InvoiceStatus.VOID.value:
        raise _err(status.HTTP_409_CONFLICT, "INVOICE_ALREADY_VOID", "This invoice is already void.")
    before = _snap(db, inv)
    if inv.status == InvoiceStatus.ISSUED.value:
        if before["paid_paise"] > 0 or before["credit_paise"] > 0:
            raise _err(
                status.HTTP_409_CONFLICT,
                "INVOICE_HAS_ACTIVITY",
                "An invoice with payments or credit notes cannot be voided. Issue a credit note instead.",
            )
        approver_id = resolve_approver(db, ctx, "approve.credit_note", payload.approver)
        if approver_id is None:
            raise _err(status.HTTP_409_CONFLICT, "VOID_APPROVAL_REQUIRED", "Voiding an issued invoice needs an approver.")
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == inv.id)).all()
    released = [
        {"line_id": ln.id, "source_type": ln.source_type, "source_id": ln.source_id}
        for ln in lines
        if ln.source_id is not None
    ]
    from app.services import package_service

    package_service.cancel_for_invoice(db, ctx, inv, payload.reason)
    for ln in lines:
        ln.source_id = None  # frees the unique (source_type, source_id) so the item can be billed again
    inv.status = InvoiceStatus.VOID.value
    inv.void_reason = payload.reason
    inv.voided_at = config_mod.utc_now()
    inv.voided_by_staff_id = ctx.staff_id
    inv.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="invoice.void", entity_type="invoice", entity_id=inv.id, before=before,
        after={**_snap(db, inv), "released_sources": released}, patient_id=inv.patient_id, episode_id=inv.episode_id,
        reason=payload.reason,
    )
    return get_invoice_detail(db, ctx, inv.id)


def create_credit_note(db: Session, ctx: CurrentUser, invoice_id: int, payload: CreditNoteCreateRequest) -> dict:
    inv = _get_invoice(db, ctx, invoice_id)
    if inv.status != InvoiceStatus.ISSUED.value:
        raise _err(
            status.HTTP_409_CONFLICT, "INVOICE_NOT_ISSUED", "A credit note can only be raised against an issued invoice."
        )
    before = _snap(db, inv)
    amount = payload.amount_paise()
    remaining = before["total_paise"] - before["credit_paise"]
    if amount > remaining:
        raise FieldValidationError({"amount_rupees": "The credit cannot be more than the invoice amount still uncredited."})
    if payload.invoice_line_id is not None:
        line = db.scalar(
            select(InvoiceLine).where(InvoiceLine.id == payload.invoice_line_id, InvoiceLine.invoice_id == inv.id)
        )
        if line is None:
            raise FieldValidationError({"invoice_line_id": "That line is not on this invoice."})
        line_credited = db.scalar(
            select(func.coalesce(func.sum(CreditNote.amount_paise), 0)).where(
                CreditNote.invoice_line_id == line.id, CreditNote.status == "issued"
            )
        )
        if amount > line.line_total_paise - int(line_credited):
            raise FieldValidationError({"amount_rupees": "The credit cannot be more than what is left on that line."})
    approver_id = resolve_approver(db, ctx, "approve.credit_note", payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "CREDIT_NOTE_APPROVAL_REQUIRED", "A credit note needs an approver.")
    note = CreditNote(
        code=next_code(db, CODE_PREFIXES["credit_note"]),
        branch_id=ctx.branch_id,
        invoice_id=inv.id,
        patient_id=inv.patient_id,
        invoice_line_id=payload.invoice_line_id,
        amount_paise=amount,
        kind=payload.kind,
        reason=payload.reason,
        issued_by_staff_id=ctx.staff_id,
        approved_by_staff_id=approver_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(note)
    db.flush()
    write_audit(
        db, ctx, action="credit_note.create", entity_type="credit_note", entity_id=note.id,
        before=before,
        after={
            **_snap(db, inv),
            "credit_note": {"code": note.code, "amount_paise": amount, "kind": note.kind, "approved_by_staff_id": approver_id},
        },
        patient_id=inv.patient_id, episode_id=inv.episode_id, reason=payload.reason,
    )
    return get_invoice_detail(db, ctx, inv.id)


# --------------------------------------------------------------------------- reads


def _line_out(ln: InvoiceLine, names: dict[int, str], dept_names: dict[int, str]) -> dict:
    return {
        "id": ln.id,
        "source_type": ln.source_type,
        "description": ln.description,
        "qty": ln.qty,
        "unit_price_paise": ln.unit_price_paise,
        "list_price_paise": ln.list_price_paise,
        "gross_paise": ln.qty * ln.unit_price_paise,
        "discount_type": ln.discount_type,
        "discount_value": ln.discount_value,
        "discount_paise": ln.discount_paise,
        "discount_reason_value": ln.discount_reason_value,
        "discount_approved_by": names.get(ln.discount_approved_by_staff_id) if ln.discount_approved_by_staff_id else None,
        "tax_basis_points": ln.tax_basis_points,
        "tax_paise": ln.tax_paise,
        "line_total_paise": ln.line_total_paise,
        "service_date": ln.service_date.isoformat() if ln.service_date else None,
        "department_name": dept_names.get(ln.department_id) if ln.department_id else None,
        "therapist_name": names.get(ln.therapist_staff_id) if ln.therapist_staff_id else None,
    }


def _corporate_ref(db: Session, corporate_id: int | None) -> dict | None:
    if corporate_id is None:
        return None
    acct = db.get(CorporateAccount, corporate_id)
    return {"id": acct.id, "code": acct.code, "name": acct.name} if acct is not None else None


def _payment_status(inv_status: str, snap: dict, overdue: bool) -> str:
    if inv_status == InvoiceStatus.VOID.value:
        return "cancelled"
    if inv_status == InvoiceStatus.DRAFT.value:
        return "draft"
    if snap["balance_paise"] <= 0:
        return "paid"
    if overdue:
        return "overdue"
    return "partially_paid" if snap["paid_paise"] > 0 else "unpaid"


def get_invoice_detail(db: Session, ctx: CurrentUser, invoice_id: int) -> dict:
    """Single read model used by the detail screen, the print view and the tests."""
    inv = _get_invoice(db, ctx, invoice_id)
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == inv.id).order_by(InvoiceLine.id.asc())).all()
    notes = db.scalars(select(CreditNote).where(CreditNote.invoice_id == inv.id).order_by(CreditNote.id.asc())).all()
    staff_ids = {
        s
        for s in (
            *[ln.discount_approved_by_staff_id for ln in lines],
            *[ln.therapist_staff_id for ln in lines],
            *[n.issued_by_staff_id for n in notes],
            *[n.approved_by_staff_id for n in notes],
            inv.voided_by_staff_id,
        )
        if s
    }
    names = (
        {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(staff_ids))).all()} if staff_ids else {}
    )
    dept_names = {d.id: d.name for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id)).all()}
    patient = db.get(Patient, inv.patient_id)
    branch = db.get(Branch, inv.branch_id)
    snap = _snap(db, inv)
    totals = {
        "subtotal_paise": sum(ln.qty * ln.unit_price_paise for ln in lines),
        "discount_paise": sum(ln.discount_paise for ln in lines),
        "tax_paise": sum(ln.tax_paise for ln in lines),
        "total_paise": snap["total_paise"],
        "credit_paise": snap["credit_paise"],
        "waived_paise": snap["waived_paise"],
        "paid_paise": snap["paid_paise"],
        "balance_paise": snap["balance_paise"],
    }
    pay_rows = db.execute(
        select(Payment.id, Payment.code, Payment.method_value, Payment.reference, Payment.business_date, Payment.status, PaymentAllocation.amount_paise)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(PaymentAllocation.invoice_id == inv.id)
        .order_by(PaymentAllocation.id)
    ).all()
    app_rows = db.execute(
        select(Payment.id, Payment.code, Payment.status, CreditApplication.amount_paise, CreditApplication.at)
        .join(CreditApplication, CreditApplication.payment_id == Payment.id)
        .where(CreditApplication.invoice_id == inv.id)
        .order_by(CreditApplication.id)
    ).all()
    waiver_rows = db.scalars(select(InvoiceWaiver).where(InvoiceWaiver.invoice_id == inv.id).order_by(InvoiceWaiver.id)).all()
    waiver_names = {s_.id: s_.full_name for s_ in db.scalars(select(Staff).where(Staff.id.in_({w.approved_by_staff_id for w in waiver_rows}))).all()} if waiver_rows else {}
    today = _today(ctx)
    overdue = (
        inv.status == InvoiceStatus.ISSUED.value
        and inv.due_date is not None
        and inv.due_date < today
        and snap["balance_paise"] > 0
    )
    inv_date = _local_date(ctx, inv.issued_at or inv.created_at)
    return {
        "id": inv.id,
        "code": inv.code,
        "status": inv.status,
        "corporate_account": _corporate_ref(db, inv.corporate_account_id),
        "payment_status": _payment_status(inv.status, snap, overdue),
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name} if patient else None,
        "invoice_date": inv_date.isoformat(),
        "issued_at": inv.issued_at.isoformat() if inv.issued_at else None,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "overdue": overdue,
        "void_reason": inv.void_reason,
        "voided_at": inv.voided_at.isoformat() if inv.voided_at else None,
        "voided_by": names.get(inv.voided_by_staff_id) if inv.voided_by_staff_id else None,
        "lines": [_line_out(ln, names, dept_names) for ln in lines],
        "credit_notes": [
            {
                "id": n.id,
                "code": n.code,
                "amount_paise": n.amount_paise,
                "kind": n.kind,
                "reason": n.reason,
                "status": n.status,
                "invoice_line_id": n.invoice_line_id,
                "issued_by": names.get(n.issued_by_staff_id),
                "approved_by": names.get(n.approved_by_staff_id),
                "issued_at": n.issued_at.isoformat() if n.issued_at else None,
            }
            for n in notes
        ],
        "totals": totals,
        "payments": [
            {"payment_id": pid, "receipt_number": code, "method_value": m, "reference": ref, "business_date": bd.isoformat(), "status": st, "amount_paise": amt}
            for pid, code, m, ref, bd, st, amt in pay_rows
        ],
        "advance_applications": [
            {"payment_id": pid, "receipt_number": code, "status": st, "amount_paise": amt, "at": at.isoformat() if at else None}
            for pid, code, st, amt, at in app_rows
        ],
        "waivers": [
            {"code": w.code, "amount_paise": w.amount_paise, "reason_value": w.reason_value, "note": w.note, "approved_by": waiver_names.get(w.approved_by_staff_id), "waived_at": w.waived_at.isoformat() if w.waived_at else None}
            for w in waiver_rows
        ],
        "centre": {
            "name": branch.name if branch else "",
            "letterhead_lines": get_setting(db, ctx.branch_id, "print_letterhead_lines"),
            "footer": get_setting(db, ctx.branch_id, "print_receipt_footer"),
        },
    }


def list_invoices(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None,
    status_filter: str | None,
    patient_id: int | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> dict:
    stmt = (
        select(
            Invoice.id, Invoice.code, Invoice.status, Invoice.issued_at, Invoice.created_at, Invoice.due_date,
            Patient.id, Patient.code, Patient.full_name,
        )
        .join(Patient, Patient.id == Invoice.patient_id)
        .where(Invoice.branch_id == ctx.branch_id, visible_entity_filter("invoice", ctx))
    )
    if status_filter:
        stmt = stmt.where(Invoice.status == status_filter)
    if patient_id:
        stmt = stmt.where(Invoice.patient_id == patient_id)
    if q:
        like = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                Invoice.code.ilike(like, escape="\\"),
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
            )
        )
    matched: list[dict] = []
    for inv_id, code, inv_status, issued_at, created_at, due, pid, pcode, pname in db.execute(
        stmt.order_by(Invoice.id.desc())
    ).all():
        inv_date = _local_date(ctx, issued_at or created_at)
        if date_from and inv_date < date_from:
            continue
        if date_to and inv_date > date_to:
            continue
        matched.append(
            {
                "id": inv_id, "code": code, "status": inv_status, "invoice_date": inv_date, "due_date": due,
                "patient_id": pid, "patient_code": pcode, "patient_name": pname,
            }
        )
    total = len(matched)
    today = _today(ctx)
    items = []
    for r in matched[(page - 1) * page_size : page * page_size]:
        t, paid, credit, bal = db.execute(
            text("SELECT total_paise, paid_paise, credit_paise, balance_paise FROM v_invoice_balance WHERE invoice_id = :i"),
            {"i": r["id"]},
        ).one()
        overdue = r["status"] == "issued" and r["due_date"] is not None and r["due_date"] < today and bal > 0
        items.append(
            {
                **r,
                "invoice_date": r["invoice_date"].isoformat(),
                "due_date": r["due_date"].isoformat() if r["due_date"] else None,
                "total_paise": t,
                "paid_paise": paid,
                "credit_paise": credit,
                "balance_paise": bal,
                "overdue": overdue,
                "payment_status": _payment_status(r["status"], {"balance_paise": bal, "paid_paise": paid}, overdue),
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def billing_summary(db: Session, ctx: CurrentUser) -> dict:
    """KPI chips for the invoices screen, read from the canonical views."""
    today = _today(ctx)
    invoiced_today = outstanding = outstanding_count = drafts = 0
    for inv_id, inv_status, issued_at in db.execute(
        select(Invoice.id, Invoice.status, Invoice.issued_at).where(
            Invoice.branch_id == ctx.branch_id, visible_entity_filter("invoice", ctx), Invoice.status != "void"
        )
    ).all():
        if inv_status == "draft":
            drafts += 1
            continue
        total, credit, bal = db.execute(
            text("SELECT total_paise, credit_paise, balance_paise FROM v_invoice_balance WHERE invoice_id = :i"),
            {"i": inv_id},
        ).one()
        if issued_at is not None and _local_date(ctx, issued_at) == today:
            invoiced_today += total - credit
        if bal > 0:
            outstanding += bal
            outstanding_count += 1
    return {
        "invoiced_today_paise": invoiced_today,
        "outstanding_paise": outstanding,
        "outstanding_invoices": outstanding_count,
        "draft_invoices": drafts,
    }


def patient_billing_account(db: Session, ctx: CurrentUser, patient_id: int) -> dict:
    patient = _patient_or_404(db, patient_id)
    acct = billing_interface.get_patient_account(db, patient_id)
    drafts = db.scalar(
        select(func.count())
        .select_from(Invoice)
        .where(Invoice.patient_id == patient_id, Invoice.status == "draft", Invoice.branch_id == ctx.branch_id)
    )
    fee_service = _active_service(db, ctx, "registration")
    fee_price = resolve_rate(db, fee_service, _today(ctx), branch_id=ctx.branch_id).price_paise if fee_service is not None else None
    return {
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name},
        "billed_paise": acct.billed_paise,
        "paid_paise": acct.paid_paise,
        "advance_held_paise": acct.advance_held_paise,
        "refunded_paise": acct.refunded_paise,
        "waived_paise": acct.waived_paise,
        "dues_paise": acct.dues_paise,
        "registration_fee_status": billing_interface.get_registration_fee_status(db, patient_id),
        "registration_fee_price_paise": fee_price,
        "draft_invoices": int(drafts or 0),
    }


# --------------------------------------------------------------------------- service master


def _service_out(db: Session, ctx: CurrentUser, row: ServiceItem, dept_names: dict[int, str]) -> dict:
    resolved = resolve_rate(db, row, _today(ctx), branch_id=ctx.branch_id)
    rate_count = db.scalar(select(func.count()).select_from(ServiceRate).where(ServiceRate.service_item_id == row.id))
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "kind": row.kind,
        "pricing": row.pricing,
        "price_paise": row.price_paise,
        "category_value": row.category_value,
        "department_id": row.department_id,
        "department_name": dept_names.get(row.department_id) if row.department_id else None,
        "description": row.description,
        "session_minutes": row.session_minutes,
        "ward_type_value": row.ward_type_value,
        "tax_enabled": row.tax_enabled,
        "tax_basis_points": row.tax_basis_points,
        "effective_from": row.effective_from.isoformat() if row.effective_from else None,
        "is_active": row.is_active,
        "rate_count": int(rate_count or 0),
        "current_price_paise": resolved.price_paise,
        "current_price_source": resolved.source,
    }


def _dept_names(db: Session, ctx: CurrentUser) -> dict[int, str]:
    return {d.id: d.name for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id)).all()}


def list_services(db: Session, ctx: CurrentUser, *, q: str | None, include_inactive: bool) -> list[dict]:
    stmt = select(ServiceItem).where(ServiceItem.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(ServiceItem.is_active.is_(True))
    if q:
        stmt = stmt.where(ServiceItem.name.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    rows = db.scalars(stmt.order_by(ServiceItem.name.asc(), ServiceItem.id.asc())).all()
    names = _dept_names(db, ctx)
    return [_service_out(db, ctx, r, names) for r in rows]


def upsert_service(db: Session, ctx: CurrentUser, payload: ServiceUpsertRequest, service_id: int | None) -> dict:
    fields: dict[str, str] = {}
    if payload.kind == "bed_day" and not payload.ward_type_value:
        fields["ward_type_value"] = "Ward type is required for bed day services."
    if payload.category_value is not None:
        ok = db.scalar(
            select(RefItem.id).where(
                RefItem.list_key == "service_category", RefItem.value == payload.category_value, RefItem.is_active.is_(True)
            )
        )
        if ok is None:
            fields["category_value"] = "Pick a category from the list."
    if payload.department_id is not None:
        dept = db.scalar(
            select(Department.id).where(
                Department.id == payload.department_id, Department.branch_id == ctx.branch_id, Department.is_active.is_(True)
            )
        )
        if dept is None:
            fields["department_id"] = "Pick a department from the list."
    tax_bp = 0
    try:
        tax_bp = payload.tax_basis_points()
    except ValueError as exc:
        fields["tax_percent"] = str(exc)
    if fields:
        raise FieldValidationError(fields)

    names = _dept_names(db, ctx)
    if service_id is None:
        row = ServiceItem(code=next_code(db, CODE_PREFIXES["service_item"]), branch_id=ctx.branch_id, created_by_staff_id=ctx.staff_id)
        db.add(row)
        before = None
    else:
        row = db.scalar(select(ServiceItem).where(ServiceItem.id == service_id, ServiceItem.branch_id == ctx.branch_id))
        if row is None:
            raise _err(status.HTTP_404_NOT_FOUND, "SERVICE_NOT_FOUND", "Service not found.")
        before = _service_out(db, ctx, row, names)
    row.name = payload.name
    row.kind = payload.kind
    row.pricing = payload.pricing
    row.price_paise = payload.price_paise()
    row.category_value = payload.category_value
    row.department_id = payload.department_id
    row.description = payload.description
    row.session_minutes = payload.session_minutes
    row.ward_type_value = payload.ward_type_value
    row.tax_enabled = payload.tax_enabled
    row.tax_basis_points = tax_bp
    row.effective_from = payload.effective_from or row.effective_from or _today(ctx)
    row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        raise _err(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_ACTIVE_SERVICE_PRICE",
            "An active service already exists for this branch, kind and ward type.",
        ) from exc
    after = _service_out(db, ctx, row, names)
    write_audit(
        db, ctx, action="service_item.create" if service_id is None else "service_item.update",
        entity_type="service_item", entity_id=row.id, before=before, after=after,
    )
    return after


def billing_options(db: Session, ctx: CurrentUser) -> dict:
    def ref(key: str) -> list[dict]:
        rows = db.scalars(
            select(RefItem).where(RefItem.list_key == key, RefItem.is_active.is_(True)).order_by(RefItem.sort_order, RefItem.id)
        ).all()
        return [{"value": r.value, "label": r.label} for r in rows]

    departments = db.scalars(
        select(Department).where(Department.branch_id == ctx.branch_id, Department.is_active.is_(True)).order_by(Department.name)
    ).all()
    staff = db.execute(
        select(Staff.id, Staff.full_name)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(StaffBranch.branch_id == ctx.branch_id, Staff.status == "active")
        .order_by(Staff.full_name)
    ).all()
    return {
        "service_categories": ref("service_category"),
        "discount_reasons": ref("discount_reason"),
        "departments": [{"id": d.id, "name": d.name} for d in departments],
        "therapists": [{"id": i, "name": n} for i, n in staff],
        "discount_approval_threshold_percent": int(get_setting(db, ctx.branch_id, "discount_approval_threshold_percent")),
        "can_self_approve_discount": ctx.has_approval("approve.discount"),
        "can_self_approve_credit_note": ctx.has_approval("approve.credit_note"),
        "can_self_approve_waiver": ctx.has_approval("approve.waive_dues"),
        "can_self_approve_reversal": ctx.has_approval("approve.payment_reversal"),
        "can_self_approve_refund": ctx.has_approval("approve.refund") or ctx.has_approval("approve.payment_reversal"),
        "payment_methods": ref("payment_method"),
        "services": [
            {"id": r.id, "name": r.name, "kind": r.kind}
            for r in db.scalars(select(ServiceItem).where(ServiceItem.branch_id == ctx.branch_id, ServiceItem.is_active.is_(True)).order_by(ServiceItem.name)).all()
        ],
        "refund_requires_approval": bool(get_setting(db, ctx.branch_id, "refund_requires_approval")),
    }
