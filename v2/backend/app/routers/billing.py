"""Billing B-1 endpoints: service and rate master, billable items, invoices, credit notes."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser, get_current_user
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.schemas.billing import (
    CreditNoteCreateRequest,
    InvoiceCreateRequest,
    InvoiceIssueRequest,
    InvoicePreviewRequest,
    InvoiceVoidRequest,
    RateCreateRequest,
    ServiceUpsertRequest,
)
from app.services import billing_service, rate_service
from app.services.patient_service import get_patient_in_scope

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]
VIEW_KEYS = ("billing.view", "billing.collect", "billing.catalogue", "billing.reconcile")


def _denied(key: str, level: str) -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED", f"Missing permission {key} ({level})")


def require_billing_view(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if any(ctx.has_permission(k, "view") for k in VIEW_KEYS):
        return ctx
    raise _denied("billing.view", "view")


def require_billing_collect(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if ctx.has_permission("billing.collect", "edit"):
        return ctx
    raise _denied("billing.collect", "edit")


def require_catalogue_view(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if ctx.has_permission("billing.catalogue", "view") or ctx.has_permission("admin", "view"):
        return ctx
    raise _denied("billing.catalogue", "view")


def require_catalogue_edit(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if ctx.has_permission("billing.catalogue", "edit") or ctx.has_permission("admin", "edit"):
        return ctx
    raise _denied("billing.catalogue", "edit")


# ---- options and summary


@router.get("/api/billing/options")
def billing_options(ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return billing_service.billing_options(db, ctx)


@router.get("/api/billing/summary")
def billing_summary(ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return billing_service.billing_summary(db, ctx)


# ---- service and rate master


@router.get("/api/billing/services")
def list_services(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_catalogue_view),
    db: Session = Depends(get_db),
) -> list[dict]:
    return billing_service.list_services(db, ctx, q=q, include_inactive=include_inactive)


@router.post("/api/billing/services", status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceUpsertRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)
) -> dict:
    out = billing_service.upsert_service(db, ctx, payload, None)
    db.commit()
    return out


@router.put("/api/billing/services/{service_id}")
def update_service(
    service_id: PositiveId,
    payload: ServiceUpsertRequest,
    ctx: CurrentUser = Depends(require_catalogue_edit),
    db: Session = Depends(get_db),
) -> dict:
    out = billing_service.upsert_service(db, ctx, payload, service_id)
    db.commit()
    return out


@router.get("/api/billing/services/{service_id}/rates")
def list_rates(
    service_id: PositiveId, ctx: CurrentUser = Depends(require_catalogue_view), db: Session = Depends(get_db)
) -> list[dict]:
    return rate_service.list_rates(db, ctx, service_id)


@router.post("/api/billing/services/{service_id}/rates", status_code=status.HTTP_201_CREATED)
def create_rate(
    service_id: PositiveId,
    payload: RateCreateRequest,
    ctx: CurrentUser = Depends(require_catalogue_edit),
    db: Session = Depends(get_db),
) -> dict:
    out = rate_service.create_rate(db, ctx, service_id, payload)
    db.commit()
    return out


@router.get("/api/billing/services/{service_id}/resolve-rate")
def resolve_service_rate(
    service_id: PositiveId,
    on_date: date = Query(alias="date"),
    department_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    therapist_staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_catalogue_view),
    db: Session = Depends(get_db),
) -> dict:
    from app.models.catalogues import ServiceItem
    from sqlalchemy import select

    service = db.scalar(select(ServiceItem).where(ServiceItem.id == service_id, ServiceItem.branch_id == ctx.branch_id))
    if service is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SERVICE_NOT_FOUND", "Service not found.")
    resolved = rate_service.resolve_rate(
        db, service, on_date, branch_id=ctx.branch_id, department_id=department_id, therapist_staff_id=therapist_staff_id
    )
    return {"price_paise": resolved.price_paise, "source": resolved.source, "rate_id": resolved.rate_id}


# ---- patient billing


@router.get("/api/billing/patients/{patient_id}/billable-items")
def billable_items(
    patient_id: PositiveId, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    get_patient_in_scope(db, ctx, patient_id)
    return billing_service.list_billable_items(db, ctx, patient_id)


@router.get("/api/billing/patients/{patient_id}/account")
def patient_account(
    patient_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)
) -> dict:
    return billing_service.patient_billing_account(db, ctx, patient_id)


# ---- invoices


@router.post("/api/invoices/preview")
def preview_invoice(
    payload: InvoicePreviewRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    get_patient_in_scope(db, ctx, payload.patient_id)
    return billing_service.preview_invoice(db, ctx, payload)


@router.post("/api/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: InvoiceCreateRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    get_patient_in_scope(db, ctx, payload.patient_id)
    out = billing_service.create_draft_invoice(db, ctx, payload)
    db.commit()
    return out


@router.get("/api/invoices")
def list_invoices(
    q: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(draft|issued|void)$"),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    return billing_service.list_invoices(
        db, ctx, q=q, status_filter=status_filter, patient_id=patient_id, date_from=date_from, date_to=date_to,
        page=page, page_size=page_size,
    )


@router.get("/api/invoices/{invoice_id}")
def get_invoice(
    invoice_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)
) -> dict:
    return billing_service.get_invoice_detail(db, ctx, invoice_id)


@router.get("/api/invoices/{invoice_id}/print")
def print_invoice(
    invoice_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)
) -> dict:
    """Print view data: exactly the same read model as the invoice detail screen."""
    return billing_service.get_invoice_detail(db, ctx, invoice_id)


@router.post("/api/invoices/{invoice_id}/issue")
def issue_invoice(
    invoice_id: PositiveId,
    payload: InvoiceIssueRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    out = billing_service.issue_invoice(db, ctx, invoice_id, payload)
    db.commit()
    return out


@router.post("/api/invoices/{invoice_id}/void")
def void_invoice(
    invoice_id: PositiveId,
    payload: InvoiceVoidRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    out = billing_service.void_invoice(db, ctx, invoice_id, payload)
    db.commit()
    return out


@router.post("/api/invoices/{invoice_id}/credit-notes", status_code=status.HTTP_201_CREATED)
def create_credit_note(
    invoice_id: PositiveId,
    payload: CreditNoteCreateRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    out = billing_service.create_credit_note(db, ctx, invoice_id, payload)
    db.commit()
    return out
