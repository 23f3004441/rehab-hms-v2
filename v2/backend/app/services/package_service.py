"""Billing B-3: package catalogue, sale, session consumption, expiry, renewal, unused refund and measures."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.config import ensure_utc
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError, escape_like
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import CreditNote, Invoice, InvoiceLine, PackagePurchase, PackageSessionUse
from app.models.catalogues import Package, PackageService, ServiceItem
from app.models.clinical import Appointment
from app.models.enums import InvoiceKind, InvoiceStatus
from app.models.foundation import Department
from app.models.patients import Patient
from app.schemas.billing import CreditNoteCreateRequest, InvoiceIssueRequest
from app.schemas.collections import RefundRequestCreate
from app.schemas.packages import PackageSaleRequest, PackageUpsertRequest, RefundUnusedRequest, ReverseUseRequest
from app.services import billing_interface, billing_service, collections_service
from app.services.billing_service import KIND_MAP, _active_service, resolve_approver

APPROVAL_KEY = "approve.credit_note"
MEMBERSHIP_DAYS = {"monthly": 30, "quarterly": 90}


def _err(code_status: int, code: str, message: str, **extra: Any) -> AppError:
    return AppError(code_status, code, message, extra=extra or None)


def _today(ctx: CurrentUser) -> date:
    return config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _local_date(ctx: CurrentUser, dt) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _rupees(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"


# --------------------------------------------------------------------------- catalogue


def _dept_names(db: Session, ctx: CurrentUser) -> dict[int, str]:
    return {d.id: d.name for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id)).all()}


def _package_out(db: Session, p: Package, dept_names: dict[int, str]) -> dict:
    services = db.execute(
        select(ServiceItem.id, ServiceItem.name, ServiceItem.kind)
        .join(PackageService, PackageService.service_item_id == ServiceItem.id)
        .where(PackageService.package_id == p.id)
        .order_by(ServiceItem.name)
    ).all()
    sold = db.scalar(select(func.count()).select_from(PackagePurchase).where(PackagePurchase.package_id == p.id))
    kind = "fixed_sessions" if p.kind == "fixed_sessions" else f"{p.period}_membership"
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "kind": kind,
        "price_paise": p.price_paise,
        "sessions_count": p.sessions_count if p.kind == "fixed_sessions" else None,
        "sessions_per_period": p.sessions_per_period,
        "sessions_total": p.sessions_count,
        "valid_days": p.valid_days,
        "department_id": p.department_id,
        "department_name": dept_names.get(p.department_id) if p.department_id else None,
        "services": [{"id": i, "name": n, "kind": k} for i, n, k in services],
        "tax_enabled": p.tax_enabled,
        "tax_basis_points": p.tax_basis_points,
        "is_active": p.is_active,
        "sold_count": int(sold or 0),
    }


def list_packages(db: Session, ctx: CurrentUser, *, q: str | None, include_inactive: bool) -> list[dict]:
    stmt = select(Package).where(Package.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(Package.is_active.is_(True))
    if q:
        stmt = stmt.where(Package.name.ilike(f"%{escape_like(q.strip())}%", escape="\\"))
    names = _dept_names(db, ctx)
    return [_package_out(db, p, names) for p in db.scalars(stmt.order_by(Package.name, Package.id)).all()]


def upsert_package(db: Session, ctx: CurrentUser, payload: PackageUpsertRequest, package_id: int | None) -> dict:
    if package_id is not None and db.scalar(select(Package.id).where(Package.id == package_id, Package.branch_id == ctx.branch_id)) is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PACKAGE_NOT_FOUND", "Package not found.")
    fields: dict[str, str] = {}
    if payload.department_id is not None:
        ok = db.scalar(
            select(Department.id).where(
                Department.id == payload.department_id, Department.branch_id == ctx.branch_id, Department.is_active.is_(True)
            )
        )
        if ok is None:
            fields["department_id"] = "Pick a department from the list."
    found = db.scalars(
        select(ServiceItem.id).where(
            ServiceItem.id.in_(payload.service_ids), ServiceItem.branch_id == ctx.branch_id, ServiceItem.is_active.is_(True)
        )
    ).all()
    if len(found) != len(payload.service_ids):
        fields["service_ids"] = "Choose services that are active."
    tax_bp = 0
    try:
        tax_bp = payload.tax_basis_points()
    except ValueError as exc:
        fields["tax_percent"] = str(exc)
    dup = db.scalar(
        select(Package.id).where(
            Package.branch_id == ctx.branch_id, func.lower(Package.name) == payload.name.lower(), Package.id != (package_id or 0)
        )
    )
    if dup is not None:
        fields["name"] = "A package with this name already exists."
    if fields:
        raise FieldValidationError(fields)

    names = _dept_names(db, ctx)
    if package_id is None:
        row = Package(code=next_code(db, CODE_PREFIXES["package"]), branch_id=ctx.branch_id, created_by_staff_id=ctx.staff_id)
        db.add(row)
        before = None
    else:
        row = db.scalar(select(Package).where(Package.id == package_id, Package.branch_id == ctx.branch_id))
        if row is None:
            raise _err(status.HTTP_404_NOT_FOUND, "PACKAGE_NOT_FOUND", "Package not found.")
        before = _package_out(db, row, names)
    row.name = payload.name
    row.price_paise = payload.price_paise()
    row.department_id = payload.department_id
    row.tax_enabled = payload.tax_enabled
    row.tax_basis_points = tax_bp
    row.is_active = payload.is_active
    if payload.kind == "fixed_sessions":
        row.kind, row.period = "fixed_sessions", None
        row.sessions_count, row.valid_days, row.sessions_per_period = payload.sessions_count, payload.valid_days, None
    else:
        period = "monthly" if payload.kind == "monthly_membership" else "quarterly"
        row.kind, row.period = "membership", period
        row.sessions_per_period = row.sessions_count = payload.sessions_per_period
        row.valid_days = MEMBERSHIP_DAYS[period]
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    existing = {r.service_item_id: r for r in db.scalars(select(PackageService).where(PackageService.package_id == row.id)).all()}
    for sid, link in existing.items():
        if sid not in payload.service_ids:
            db.delete(link)
    for sid in payload.service_ids:
        if sid not in existing:
            db.add(PackageService(package_id=row.id, service_item_id=sid, created_by_staff_id=ctx.staff_id))
    db.flush()
    after = _package_out(db, row, names)
    write_audit(
        db, ctx, action="package.create" if package_id is None else "package.update", entity_type="package",
        entity_id=row.id, before=before, after=after,
    )
    return after


# --------------------------------------------------------------------------- purchases


def _balance_row(db: Session, purchase_id: int) -> dict:
    r = db.execute(
        text(
            "SELECT sessions_total, sessions_used, sessions_remaining, price_paise, billed_paise, collected_paise, "
            "consumed_value_paise, receivable_paise, adjustment_paise FROM v_package_balance WHERE purchase_id = :p"
        ),
        {"p": purchase_id},
    ).one()
    keys = (
        "sessions_total", "sessions_used", "sessions_remaining", "price_paise", "billed_paise", "collected_paise",
        "consumed_value_paise", "receivable_paise", "adjustment_paise",
    )
    return dict(zip(keys, (int(x or 0) for x in r)))


def effective_status(pp: PackagePurchase, remaining: int, today: date) -> str:
    """Status derived from the stored status, the dates and the session balance."""
    if pp.status == "active":
        if pp.valid_to < today:
            return "expired"
        if remaining <= 0:
            return "completed"
    return pp.status


def _get_purchase(db: Session, ctx: CurrentUser, purchase_id: int) -> PackagePurchase:
    pp = db.scalar(select(PackagePurchase).where(PackagePurchase.id == purchase_id, PackagePurchase.branch_id == ctx.branch_id))
    if pp is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PURCHASE_NOT_FOUND", "Package purchase not found.")
    return pp


def measures(db: Session, ctx: CurrentUser, purchase_id: int) -> dict:
    """Billed, collected, recognised, deferred, receivable, advance, refunded and adjustment as separate measures."""
    pp = _get_purchase(db, ctx, purchase_id)
    b = _balance_row(db, pp.id)
    basis = get_setting(db, ctx.branch_id, "package_revenue_recognition")
    refunded = advance_applied = 0
    if pp.invoice_id is not None:
        refunded = int(
            db.execute(text("SELECT COALESCE(SUM(amount_paise), 0) FROM refund WHERE invoice_id = :i"), {"i": pp.invoice_id}).scalar() or 0
        )
        advance_applied = int(
            db.execute(
                text(
                    "SELECT COALESCE(SUM(ca.amount_paise), 0) FROM credit_application ca JOIN payment p ON p.id = ca.payment_id "
                    "WHERE ca.invoice_id = :i AND p.status = 'valid'"
                ),
                {"i": pp.invoice_id},
            ).scalar()
            or 0
        )
    if basis == "on_collection":
        recognised, deferred = b["collected_paise"], 0
    else:
        recognised = min(b["consumed_value_paise"], b["billed_paise"])
        deferred = max(0, b["collected_paise"] - recognised)
    return {
        "basis": basis,
        "billed_paise": b["billed_paise"],
        "collected_paise": b["collected_paise"],
        "recognised_paise": recognised,
        "deferred_paise": deferred,
        "receivable_paise": max(0, b["receivable_paise"]),
        "overpaid_paise": max(0, -b["receivable_paise"]),
        "advance_applied_paise": advance_applied,
        "refunded_paise": refunded,
        "adjustment_paise": b["adjustment_paise"],
        "consumed_value_paise": b["consumed_value_paise"],
    }


def _summary(db: Session, ctx: CurrentUser, pp: PackagePurchase, *, detail: bool = False) -> dict:
    b = _balance_row(db, pp.id)
    today = _today(ctx)
    pkg = db.get(Package, pp.package_id)
    patient = db.get(Patient, pp.patient_id)
    inv = db.get(Invoice, pp.invoice_id) if pp.invoice_id else None
    out = {
        "id": pp.id,
        "code": pp.code,
        "status": pp.status,
        "effective_status": effective_status(pp, b["sessions_remaining"], today),
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name} if patient else None,
        "package": {"id": pkg.id, "name": pkg.name, "kind": pkg.kind, "period": pkg.period} if pkg else None,
        "purchased_on": pp.purchased_on.isoformat(),
        "valid_from": pp.valid_from.isoformat(),
        "valid_to": pp.valid_to.isoformat(),
        "sessions_total": b["sessions_total"],
        "sessions_used": b["sessions_used"],
        "sessions_remaining": b["sessions_remaining"],
        "price_paise": pp.price_paise_snapshot,
        "invoice": {"id": inv.id, "code": inv.code, "status": inv.status} if inv else None,
        "days_left": max(0, (pp.valid_to - today).days) if pp.status == "active" else 0,
    }
    if detail:
        uses = db.execute(
            select(PackageSessionUse, Appointment.code)
            .join(Appointment, Appointment.id == PackageSessionUse.appointment_id)
            .where(PackageSessionUse.package_purchase_id == pp.id)
            .order_by(PackageSessionUse.id)
        ).all()
        old = db.get(PackagePurchase, pp.renewed_from_id) if pp.renewed_from_id else None
        renewals = db.scalars(select(PackagePurchase.code).where(PackagePurchase.renewed_from_id == pp.id)).all()
        out.update(
            {
                "uses": [
                    {
                        "id": u.id, "appointment_id": u.appointment_id, "appointment_code": code,
                        "used_on": u.used_on.isoformat(), "status": u.status, "reversed_reason": u.reversed_reason,
                    }
                    for u, code in uses
                ],
                "measures": measures(db, ctx, pp.id),
                "renewed_from": old.code if old else None,
                "renewed_by": list(renewals),
                "closed_at": pp.closed_at.isoformat() if pp.closed_at else None,
                "close_reason": pp.close_reason,
                "activated_at": pp.activated_at.isoformat() if pp.activated_at else None,
            }
        )
    return out


def purchase_detail(db: Session, ctx: CurrentUser, purchase_id: int) -> dict:
    pp = _get_purchase(db, ctx, purchase_id)
    sync_patient_packages(db, ctx, pp.patient_id)
    return _summary(db, ctx, pp, detail=True)


def list_purchases(
    db: Session, ctx: CurrentUser, *, patient_id: int | None, status_filter: str | None, q: str | None, page: int, page_size: int
) -> dict:
    stmt = (
        select(PackagePurchase)
        .join(Patient, Patient.id == PackagePurchase.patient_id)
        .where(PackagePurchase.branch_id == ctx.branch_id)
    )
    if patient_id:
        stmt = stmt.where(PackagePurchase.patient_id == patient_id)
    if q:
        like = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            Patient.full_name.ilike(like, escape="\\") | Patient.code.ilike(like, escape="\\") | PackagePurchase.code.ilike(like, escape="\\")
        )
    items = []
    for pp in db.scalars(stmt.order_by(PackagePurchase.id.desc())).all():
        s = _summary(db, ctx, pp)
        if status_filter and s["effective_status"] != status_filter:
            continue
        items.append(s)
    return {"items": items[(page - 1) * page_size : page * page_size], "total": len(items), "page": page, "page_size": page_size}


def patient_packages(db: Session, ctx: CurrentUser, patient_id: int) -> dict:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    sync_patient_packages(db, ctx, patient_id)
    rows = db.scalars(
        select(PackagePurchase).where(PackagePurchase.patient_id == patient_id, PackagePurchase.branch_id == ctx.branch_id).order_by(PackagePurchase.id.desc())
    ).all()
    items = [_summary(db, ctx, pp) for pp in rows]
    live = [i for i in items if i["effective_status"] == "active"]
    return {
        "patient": {"id": patient.id, "code": patient.code, "full_name": patient.full_name},
        "purchases": items,
        "active_count": len(live),
        "sessions_remaining": sum(i["sessions_remaining"] for i in live),
        "next_expiry": min((i["valid_to"] for i in live), default=None),
    }


def _create_purchase(db: Session, ctx: CurrentUser, patient: Patient, pkg: Package, *, renewed_from_id: int | None) -> PackagePurchase:
    today = _today(ctx)
    total = pkg.sessions_per_period if pkg.kind == "membership" else pkg.sessions_count
    pp = PackagePurchase(
        code=next_code(db, CODE_PREFIXES["package_purchase"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        package_id=pkg.id,
        purchased_on=today,
        valid_from=today,
        valid_to=today + timedelta(days=pkg.valid_days - 1),
        sessions_total=total,
        price_paise_snapshot=pkg.price_paise,
        status="pending_payment",
        renewed_from_id=renewed_from_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(pp)
    db.flush()
    invoice = Invoice(
        code=next_code(db, CODE_PREFIXES["invoice"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        kind=InvoiceKind.CLINICAL.value,
        status=InvoiceStatus.DRAFT.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(invoice)
    db.flush()  # newest draft, so add_invoice_line appends here
    write_audit(
        db, ctx, action="invoice.create", entity_type="invoice", entity_id=invoice.id,
        after={"code": invoice.code, "status": "draft", "package_purchase": pp.code}, patient_id=patient.id,
    )
    line_id = billing_interface.add_invoice_line(
        db, ctx, patient_id=patient.id, episode_id=None, source_type="package_instalment", source_id=pp.id,
        description=f"{pkg.name} ({total} sessions)", qty=1, unit_price_paise=pkg.price_paise,
        tax_basis_points=pkg.tax_basis_points if pkg.tax_enabled else 0,
    )
    line = db.get(InvoiceLine, line_id)
    line.department_id = pkg.department_id
    line.service_date = today
    pp.invoice_id = invoice.id
    db.flush()
    write_audit(
        db, ctx, action="package.sell" if renewed_from_id is None else "package.renew", entity_type="package_purchase", entity_id=pp.id,
        after={
            "code": pp.code, "package": pkg.name, "price_paise": pkg.price_paise, "sessions_total": total,
            "invoice_id": invoice.id, "renewed_from_id": renewed_from_id,
        },
        patient_id=patient.id,
    )
    return pp


def sell_package(db: Session, ctx: CurrentUser, payload: PackageSaleRequest) -> dict:
    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise _err(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")
    pkg = db.scalar(select(Package).where(Package.id == payload.package_id, Package.branch_id == ctx.branch_id))
    if pkg is None or not pkg.is_active:
        raise FieldValidationError({"package_id": "Pick an active package."})
    pp = _create_purchase(db, ctx, patient, pkg, renewed_from_id=None)
    if payload.issue:
        billing_service.issue_invoice(db, ctx, pp.invoice_id, InvoiceIssueRequest())
        db.refresh(pp)
    return _summary(db, ctx, pp, detail=True)


def activate_for_invoice(db: Session, ctx: CurrentUser, inv: Invoice) -> None:
    """Called when an invoice is issued: its package purchases become active and their dates are computed."""
    today = _today(ctx)
    for pp in db.scalars(select(PackagePurchase).where(PackagePurchase.invoice_id == inv.id, PackagePurchase.status == "pending_payment")).all():
        pkg = db.get(Package, pp.package_id)
        pp.status = "active"
        pp.activated_at = config_mod.utc_now()
        pp.valid_from = today
        pp.valid_to = today + timedelta(days=pkg.valid_days - 1)
        pp.updated_by_staff_id = ctx.staff_id
        db.flush()
        write_audit(
            db, ctx, action="package.activate", entity_type="package_purchase", entity_id=pp.id,
            after={"valid_from": pp.valid_from.isoformat(), "valid_to": pp.valid_to.isoformat()}, patient_id=pp.patient_id,
        )


def cancel_for_invoice(db: Session, ctx: CurrentUser, inv: Invoice, reason: str) -> None:
    """Called when an invoice is voided: its package purchases are cancelled unless sessions were already used."""
    for pp in db.scalars(
        select(PackagePurchase).where(PackagePurchase.invoice_id == inv.id, PackagePurchase.status.in_(("pending_payment", "active")))
    ).all():
        used = db.scalar(
            select(func.count()).select_from(PackageSessionUse).where(
                PackageSessionUse.package_purchase_id == pp.id, PackageSessionUse.status == "used"
            )
        )
        if used:
            raise _err(
                status.HTTP_409_CONFLICT, "PACKAGE_IN_USE",
                "Sessions of this package were already used. Refund the unused sessions or issue a credit note instead.",
            )
        pp.status = "cancelled"
        pp.closed_at = config_mod.utc_now()
        pp.close_reason = reason
        pp.updated_by_staff_id = ctx.staff_id
        write_audit(db, ctx, action="package.cancel", entity_type="package_purchase", entity_id=pp.id, after={"status": "cancelled"}, patient_id=pp.patient_id, reason=reason)


# --------------------------------------------------------------------------- consumption


def _covered_kinds(db: Session, package_id: int) -> set[str]:
    return set(
        db.scalars(
            select(ServiceItem.kind).join(PackageService, PackageService.service_item_id == ServiceItem.id).where(PackageService.package_id == package_id)
        ).all()
    )


def _eligible(db: Session, ctx: CurrentUser, patient_id: int, service: ServiceItem, on_date: date) -> list[PackagePurchase]:
    rows = db.scalars(
        select(PackagePurchase)
        .join(PackageService, PackageService.package_id == PackagePurchase.package_id)
        .where(
            PackagePurchase.patient_id == patient_id,
            PackagePurchase.branch_id == ctx.branch_id,
            PackagePurchase.status == "active",
            PackagePurchase.valid_from <= on_date,
            PackagePurchase.valid_to >= on_date,
            PackageService.service_item_id == service.id,
        )
        .order_by(PackagePurchase.valid_to, PackagePurchase.id)
    ).all()
    return [pp for pp in rows if _balance_row(db, pp.id)["sessions_remaining"] > 0]


def _existing_use(db: Session, appointment_id: int) -> PackageSessionUse | None:
    return db.scalar(select(PackageSessionUse).where(PackageSessionUse.appointment_id == appointment_id))


def covering_purchase(db: Session, ctx: CurrentUser, appt: Appointment, service: ServiceItem) -> PackagePurchase | None:
    """The package purchase that covers (or will cover) this visit, or None when it is billable as a single session.

    A visit with a used session is covered. A visit whose session use was reversed is billable again. Otherwise the
    earliest-expiring active package with a session left covers it, after sessions reserved by earlier visits that
    are still waiting to be completed.
    """
    use = _existing_use(db, appt.id)
    if use is not None:
        return db.get(PackagePurchase, use.package_purchase_id) if use.status == "used" else None
    for pp in _eligible(db, ctx, appt.patient_id, service, _local_date(ctx, appt.starts_at)):
        kinds = _covered_kinds(db, pp.package_id)
        waiting = 0
        for other in db.scalars(
            select(Appointment).where(
                Appointment.patient_id == appt.patient_id, Appointment.id != appt.id,
                Appointment.status.in_(("arrived", "in_progress")), Appointment.starts_at <= appt.starts_at,
            )
        ).all():
            mapped = KIND_MAP.get(other.kind)
            if mapped is None or mapped[1] not in kinds or _existing_use(db, other.id) is not None:
                continue
            if other.starts_at == appt.starts_at and other.id > appt.id:
                continue
            waiting += 1
        if _balance_row(db, pp.id)["sessions_remaining"] - waiting > 0:
            return pp
    return None


def consume_for_appointment(db: Session, ctx: CurrentUser, appointment_id: int) -> PackageSessionUse | None:
    """Create the session use for a completed visit. The Sessions module calls this when it completes a visit."""
    appt = db.scalar(select(Appointment).where(Appointment.id == appointment_id, Appointment.branch_id == ctx.branch_id))
    if appt is None or appt.status != "completed" or _existing_use(db, appt.id) is not None:
        return None
    mapped = KIND_MAP.get(appt.kind)
    if mapped is None:
        return None
    if db.scalar(select(InvoiceLine.id).where(InvoiceLine.source_type == mapped[0], InvoiceLine.source_id == appt.id)) is not None:
        return None  # already billed as a single session
    service = _active_service(db, ctx, mapped[1])
    if service is None:
        return None
    eligible = _eligible(db, ctx, appt.patient_id, service, _local_date(ctx, appt.starts_at))
    if not eligible:
        return None
    pp = eligible[0]
    use = PackageSessionUse(
        package_purchase_id=pp.id, appointment_id=appt.id, used_on=_local_date(ctx, appt.starts_at), qty=1,
        by_staff_id=ctx.staff_id, status="used", created_by_staff_id=ctx.staff_id, updated_by_staff_id=ctx.staff_id,
    )
    try:
        with db.begin_nested():
            db.add(use)
            db.flush()
    except IntegrityError:
        return None
    write_audit(
        db, ctx, action="package.session_use", entity_type="package_session_use", entity_id=use.id,
        after={"purchase": pp.code, "appointment": appt.code, "sessions_remaining": _balance_row(db, pp.id)["sessions_remaining"]},
        patient_id=appt.patient_id,
    )
    return use


def sync_patient_packages(db: Session, ctx: CurrentUser, patient_id: int) -> int:
    """Create session uses for completed visits a package covers (until Sessions calls consume directly)."""
    has_active = db.scalar(
        select(func.count()).select_from(PackagePurchase).where(PackagePurchase.patient_id == patient_id, PackagePurchase.status == "active")
    )
    if not has_active:
        return 0
    created = 0
    for appt in db.scalars(
        select(Appointment).where(
            Appointment.patient_id == patient_id, Appointment.branch_id == ctx.branch_id, Appointment.status == "completed"
        ).order_by(Appointment.starts_at, Appointment.id)
    ).all():
        if consume_for_appointment(db, ctx, appt.id) is not None:
            created += 1
    return created


def reverse_use(db: Session, ctx: CurrentUser, use_id: int, payload: ReverseUseRequest) -> dict:
    approver_id = resolve_approver(db, ctx, APPROVAL_KEY, payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "SESSION_REVERSAL_APPROVAL_REQUIRED", "Reversing a session use needs an approver.")
    use = db.get(PackageSessionUse, use_id)
    pp = db.get(PackagePurchase, use.package_purchase_id) if use else None
    if use is None or pp is None or pp.branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "SESSION_USE_NOT_FOUND", "Session use not found.")
    if use.status != "used":
        raise _err(status.HTTP_409_CONFLICT, "SESSION_ALREADY_REVERSED", "This session use is already reversed.")
    before = _balance_row(db, pp.id)["sessions_remaining"]
    use.status = "reversed"
    use.reversed_reason = payload.reason
    use.reversed_at = config_mod.utc_now()
    use.reversed_by_staff_id = approver_id
    use.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="package.session_reverse", entity_type="package_session_use", entity_id=use.id,
        before={"sessions_remaining": before},
        after={"sessions_remaining": _balance_row(db, pp.id)["sessions_remaining"], "approved_by_staff_id": approver_id},
        patient_id=pp.patient_id, reason=payload.reason,
    )
    return _summary(db, ctx, pp, detail=True)


# --------------------------------------------------------------------------- expiry, renewal, refund


def close_expired_packages(db: Session, branch_id: int, today: date, ctx: CurrentUser | None = None) -> int:
    """Close active purchases whose end date has passed (expired) or whose sessions are used up (completed).

    Safe to call repeatedly; intended for the later scheduler. Returns the number of purchases closed.
    """
    closed = 0
    for pp in db.scalars(select(PackagePurchase).where(PackagePurchase.branch_id == branch_id, PackagePurchase.status == "active")).all():
        remaining = _balance_row(db, pp.id)["sessions_remaining"]
        new_status = "expired" if pp.valid_to < today else ("completed" if remaining <= 0 else None)
        if new_status is None:
            continue
        pp.status = new_status
        pp.closed_at = config_mod.utc_now()
        pp.close_reason = f"Expired on {pp.valid_to.isoformat()}" if new_status == "expired" else "All sessions used"
        db.flush()
        write_audit(
            db, ctx, action=f"package.{new_status}", entity_type="package_purchase", entity_id=pp.id,
            after={"status": new_status, "sessions_remaining": remaining}, patient_id=pp.patient_id, branch_id=branch_id,
        )
        closed += 1
    return closed


def renew_purchase(db: Session, ctx: CurrentUser, purchase_id: int) -> dict:
    old = _get_purchase(db, ctx, purchase_id)
    eff = _summary(db, ctx, old)["effective_status"]
    if eff in ("pending_payment", "cancelled", "refunded"):
        raise _err(status.HTTP_409_CONFLICT, "PACKAGE_NOT_RENEWABLE", "Only an active, expired or completed package can be renewed.")
    if db.scalar(
        select(func.count()).select_from(PackagePurchase).where(
            PackagePurchase.renewed_from_id == old.id, PackagePurchase.status.in_(("pending_payment", "active"))
        )
    ):
        raise _err(status.HTTP_409_CONFLICT, "PACKAGE_ALREADY_RENEWED", "This package already has a renewal in progress.")
    pkg = db.get(Package, old.package_id)
    if not pkg.is_active:
        raise _err(status.HTTP_409_CONFLICT, "PACKAGE_INACTIVE", "This package is no longer sold.")
    patient = db.get(Patient, old.patient_id)
    pp = _create_purchase(db, ctx, patient, pkg, renewed_from_id=old.id)
    return _summary(db, ctx, pp, detail=True)


def unused_value_paise(db: Session, pp: PackagePurchase) -> int:
    """Value of unused sessions at the package rate: price less the value of used sessions (rounded half up)."""
    b = _balance_row(db, pp.id)
    return max(0, b["price_paise"] - b["consumed_value_paise"])


def refund_unused(db: Session, ctx: CurrentUser, purchase_id: int, payload: RefundUnusedRequest) -> dict:
    """Credit the unused sessions at the package rate and, when money was paid, request a refund through B-2."""
    pp = _get_purchase(db, ctx, purchase_id)
    inv = db.get(Invoice, pp.invoice_id) if pp.invoice_id else None
    if inv is None or inv.status != InvoiceStatus.ISSUED.value or pp.status not in ("active", "expired", "completed"):
        raise _err(status.HTTP_409_CONFLICT, "PACKAGE_NOT_REFUNDABLE", "Only an issued package that is not yet refunded can be refunded.")
    value = unused_value_paise(db, pp)
    remaining = _balance_row(db, pp.id)["sessions_remaining"]
    if remaining <= 0 or value <= 0:
        raise _err(status.HTTP_409_CONFLICT, "NOTHING_TO_REFUND", "There are no unused sessions to refund.")
    inv_row = db.execute(text("SELECT total_paise, credit_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}).one()
    value = min(value, int(inv_row[0]) - int(inv_row[1]))
    if value <= 0:
        raise _err(status.HTTP_409_CONFLICT, "NOTHING_TO_REFUND", "The invoice has nothing left to credit.")
    detail = billing_service.create_credit_note(
        db, ctx, inv.id,
        CreditNoteCreateRequest(amount_rupees=_rupees(value), kind="cancelled_service", reason=payload.reason, approver=payload.approver),
    )
    note_id = detail["credit_notes"][-1]["id"]
    note = db.get(CreditNote, note_id)
    refund_req = None
    refundable = collections_service.refundable_for_credit_note(db, note)
    if refundable > 0:
        refund_req = collections_service.request_refund(
            db, ctx,
            RefundRequestCreate(credit_note_id=note_id, amount_rupees=_rupees(refundable), reason=payload.reason, method_value=payload.method_value),
        )
    pp.status = "refunded"
    pp.closed_at = config_mod.utc_now()
    pp.close_reason = payload.reason
    pp.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="package.refund_unused", entity_type="package_purchase", entity_id=pp.id,
        after={"unused_sessions": remaining, "credited_paise": value, "refund_requested_paise": refundable, "credit_note_id": note_id},
        patient_id=pp.patient_id, reason=payload.reason,
    )
    return {"purchase": _summary(db, ctx, pp, detail=True), "credit_note_id": note_id, "credited_paise": value, "refund_request": refund_req}
