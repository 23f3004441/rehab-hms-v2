"""Service rate master: append-only rates, duplicate and overlap refusal, and most-specific rate resolution."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.models.billing import CorporateRate
from app.models.catalogues import ServiceItem, ServiceRate
from app.models.foundation import Department, Staff
from app.schemas.billing import RateCreateRequest

SOURCE_THERAPIST = "therapist"
SOURCE_DEPARTMENT = "department"
SOURCE_BRANCH = "branch"
SOURCE_DEFAULT = "default"
SOURCE_CORPORATE = "corporate"


@dataclass(frozen=True)
class ResolvedRate:
    price_paise: int
    source: str
    rate_id: int | None


def _in_range(rate: ServiceRate, on_date: date) -> bool:
    return rate.effective_from <= on_date and (rate.effective_to is None or on_date <= rate.effective_to)


def _tier(rate: ServiceRate) -> int:
    if rate.therapist_staff_id is not None:
        return 3
    if rate.department_id is not None:
        return 2
    if rate.branch_id is not None:
        return 1
    return 0


def _specificity(rate: ServiceRate) -> int:
    return sum(1 for v in (rate.therapist_staff_id, rate.department_id, rate.branch_id) if v is not None)


def resolve_rate(
    db: Session,
    service: ServiceItem,
    on_date: date,
    *,
    branch_id: int | None = None,
    department_id: int | None = None,
    therapist_staff_id: int | None = None,
    corporate_account_id: int | None = None,
) -> ResolvedRate:
    """Most specific effective rate wins: corporate contract, then therapist, department, branch, then the service default.

    A contracted corporate rate (valid on the date) beats every other rate when the bill is for that corporate account;
    among several valid contracts the latest start date wins.

    A scoped rate only applies when every scope column it sets matches the request. Among applicable rates the
    highest tier wins, then the most scope columns set, then the latest effective start date.
    """
    if corporate_account_id is not None:
        contracts = [
            c
            for c in db.scalars(
                select(CorporateRate).where(
                    CorporateRate.corporate_account_id == corporate_account_id, CorporateRate.service_item_id == service.id
                )
            ).all()
            if c.effective_from <= on_date and (c.effective_to is None or on_date <= c.effective_to)
        ]
        if contracts:
            best_c = max(contracts, key=lambda c: (c.effective_from, c.id))
            return ResolvedRate(best_c.price_paise, SOURCE_CORPORATE, None)
    rows = db.scalars(select(ServiceRate).where(ServiceRate.service_item_id == service.id)).all()
    applicable: list[ServiceRate] = []
    for r in rows:
        if not _in_range(r, on_date):
            continue
        if r.therapist_staff_id is not None and r.therapist_staff_id != therapist_staff_id:
            continue
        if r.department_id is not None and r.department_id != department_id:
            continue
        if r.branch_id is not None and r.branch_id != branch_id:
            continue
        applicable.append(r)
    if not applicable:
        return ResolvedRate(service.price_paise, SOURCE_DEFAULT, None)
    best = max(applicable, key=lambda r: (_tier(r), _specificity(r), r.effective_from, r.id))
    source = {3: SOURCE_THERAPIST, 2: SOURCE_DEPARTMENT, 1: SOURCE_BRANCH, 0: SOURCE_DEFAULT}[_tier(best)]
    return ResolvedRate(best.price_paise, source, best.id)


def _same_scope(rate: ServiceRate, branch_id: int | None, department_id: int | None, therapist_id: int | None) -> bool:
    """Scope equality where an empty value equals another empty value."""
    return (
        rate.branch_id == branch_id
        and rate.department_id == department_id
        and rate.therapist_staff_id == therapist_id
    )


def _rate_out(rate: ServiceRate) -> dict:
    return {
        "id": rate.id,
        "service_item_id": rate.service_item_id,
        "branch_id": rate.branch_id,
        "department_id": rate.department_id,
        "therapist_staff_id": rate.therapist_staff_id,
        "price_paise": rate.price_paise,
        "effective_from": rate.effective_from.isoformat(),
        "effective_to": rate.effective_to.isoformat() if rate.effective_to else None,
        "reason": rate.reason,
        "created_at": rate.created_at.isoformat() if rate.created_at else None,
    }


def list_rates(db: Session, ctx: CurrentUser, service_id: int) -> list[dict]:
    service = _get_service(db, ctx, service_id)
    rows = db.scalars(
        select(ServiceRate)
        .where(ServiceRate.service_item_id == service.id)
        .order_by(ServiceRate.effective_from.desc(), ServiceRate.id.desc())
    ).all()
    dept_names = {d.id: d.name for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id)).all()}
    staff_ids = {r.therapist_staff_id for r in rows if r.therapist_staff_id}
    staff_names = {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(staff_ids))).all()} if staff_ids else {}
    out = []
    for r in rows:
        item = _rate_out(r)
        item["department_name"] = dept_names.get(r.department_id) if r.department_id else None
        item["therapist_name"] = staff_names.get(r.therapist_staff_id) if r.therapist_staff_id else None
        item["scope"] = scope_label(r)
        out.append(item)
    return out


def scope_label(rate: ServiceRate) -> str:
    return {3: SOURCE_THERAPIST, 2: SOURCE_DEPARTMENT, 1: SOURCE_BRANCH, 0: SOURCE_DEFAULT}[_tier(rate)]


def _get_service(db: Session, ctx: CurrentUser, service_id: int) -> ServiceItem:
    service = db.scalar(select(ServiceItem).where(ServiceItem.id == service_id, ServiceItem.branch_id == ctx.branch_id))
    if service is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SERVICE_NOT_FOUND", "Service not found.")
    return service


def create_rate(db: Session, ctx: CurrentUser, service_id: int, payload: RateCreateRequest) -> dict:
    """Append a rate. Refuses duplicates and overlaps of the same scope. Never edits an existing price."""
    service = _get_service(db, ctx, service_id)
    branch_id = ctx.branch_id if payload.branch_scoped else None
    if payload.department_id is not None:
        dept = db.scalar(select(Department).where(Department.id == payload.department_id, Department.branch_id == ctx.branch_id))
        if dept is None:
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", "Department not found.", extra={"fields": {"department_id": "Department not found."}})
    if payload.therapist_staff_id is not None and db.get(Staff, payload.therapist_staff_id) is None:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", "Therapist not found.", extra={"fields": {"therapist_staff_id": "Therapist not found."}})

    existing = [
        r
        for r in db.scalars(select(ServiceRate).where(ServiceRate.service_item_id == service.id)).all()
        if _same_scope(r, branch_id, payload.department_id, payload.therapist_staff_id)
    ]
    nf, nt = payload.effective_from, payload.effective_to
    for r in existing:
        if r.effective_from == nf:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "RATE_DUPLICATE",
                "A rate for this service and scope already starts on that date.",
            )
    to_close: list[ServiceRate] = []
    for r in existing:
        r_end = r.effective_to
        overlaps = nf <= (r_end if r_end is not None else date.max) and r.effective_from <= (nt if nt is not None else date.max)
        if not overlaps:
            continue
        if r_end is None and r.effective_from < nf:
            to_close.append(r)  # the open-ended earlier rate ends the day before the new one starts
            continue
        raise AppError(
            status.HTTP_409_CONFLICT,
            "RATE_OVERLAP",
            "This rate overlaps another rate of the same scope. Pick dates that do not overlap.",
            extra={"overlapping_rate_id": r.id},
        )
    before_closed = [(r.id, r.effective_to) for r in to_close]
    for r in to_close:
        r.effective_to = nf - timedelta(days=1)
    rate = ServiceRate(
        service_item_id=service.id,
        branch_id=branch_id,
        department_id=payload.department_id,
        therapist_staff_id=payload.therapist_staff_id,
        price_paise=payload.price_paise(),
        effective_from=nf,
        effective_to=nt,
        reason=payload.reason,
        created_by_staff_id=ctx.staff_id,
    )
    db.add(rate)
    db.flush()
    write_audit(
        db,
        ctx,
        action="service_rate.create",
        entity_type="service_rate",
        entity_id=rate.id,
        before={"closed_rates": [{"id": rid, "effective_to": et} for rid, et in before_closed]} if before_closed else None,
        after=_rate_out(rate),
        reason=payload.reason,
    )
    return _rate_out(rate)
