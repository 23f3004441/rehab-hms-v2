"""Billing B-2 endpoints: payments, receipts, advances, waivers, refunds, registration fee, manual lines, statements."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.routers.billing import require_billing_collect, require_billing_view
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
from app.services import account_service, collections_service as svc
from app.services.patient_service import get_patient_in_scope

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


# ---- payments and receipts


@router.post("/api/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: PaymentCreateRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    get_patient_in_scope(db, ctx, payload.patient_id)
    out = svc.record_payment(db, ctx, payload)
    db.commit()
    return out


@router.get("/api/payments")
def list_payments(
    q: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(valid|reversed)$"),
    method: str | None = Query(default=None, max_length=100),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    kind: str | None = Query(default=None, pattern="^(payment|advance_deposit)$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_payments(
        db, ctx, q=q, status_filter=status_filter, method=method, patient_id=patient_id, kind=kind,
        date_from=date_from, date_to=date_to, page=page, page_size=page_size,
    )


@router.get("/api/payments/{payment_id}")
def get_payment(payment_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return svc.get_payment_detail(db, ctx, payment_id)


@router.post("/api/payments/{payment_id}/reverse")
def reverse_payment(
    payment_id: PositiveId,
    payload: PaymentReverseRequest,
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.reverse_payment(db, ctx, payment_id, payload)
    db.commit()
    return out


@router.get("/api/payments/{payment_id}/receipt")
def get_receipt(payment_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return svc.get_receipt(db, ctx, payment_id)


@router.post("/api/payments/{payment_id}/receipt/print")
def print_receipt(payment_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    out = svc.mark_receipt_printed(db, ctx, payment_id)
    db.commit()
    return out


# ---- invoice actions


@router.post("/api/invoices/{invoice_id}/apply-advance")
def apply_advance(
    invoice_id: PositiveId,
    payload: ApplyAdvanceRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.apply_advance(db, ctx, invoice_id, payload)
    db.commit()
    return out


@router.post("/api/invoices/{invoice_id}/waivers", status_code=status.HTTP_201_CREATED)
def waive_invoice(
    invoice_id: PositiveId,
    payload: WaiverRequest,
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.waive_invoice(db, ctx, invoice_id, payload)
    db.commit()
    return out


@router.post("/api/invoices/{invoice_id}/lines", status_code=status.HTTP_201_CREATED)
def add_manual_line(
    invoice_id: PositiveId,
    payload: ManualLineRequest,
    ctx: CurrentUser = Depends(require_permission("billing.manual_line", "edit")),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.add_manual_line(db, ctx, invoice_id, payload)
    db.commit()
    return out


# ---- refunds


@router.get("/api/refunds")
def list_refunds(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(requested|approved|rejected|processed)$"),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_refunds(db, ctx, status_filter=status_filter, patient_id=patient_id, page=page, page_size=page_size)


@router.post("/api/refunds", status_code=status.HTTP_201_CREATED)
def request_refund(
    payload: RefundRequestCreate, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    out = svc.request_refund(db, ctx, payload)
    db.commit()
    return out


@router.post("/api/refunds/{request_id}/decision")
def decide_refund(
    request_id: PositiveId,
    payload: RefundDecisionRequest,
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.decide_refund(db, ctx, request_id, payload)
    db.commit()
    return out


@router.post("/api/refunds/{request_id}/process")
def process_refund(
    request_id: PositiveId,
    payload: RefundProcessRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.process_refund(db, ctx, request_id, payload)
    db.commit()
    return out


@router.get("/api/refunds/{request_id}/receipt")
def refund_receipt(request_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return svc.get_refund_receipt(db, ctx, request_id)


@router.post("/api/refunds/{request_id}/receipt/print")
def print_refund_receipt(request_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    out = svc.mark_refund_receipt_printed(db, ctx, request_id)
    db.commit()
    return out


@router.get("/api/billing/patients/{patient_id}/refund-options")
def refund_options(patient_id: PositiveId, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)) -> dict:
    return svc.refund_options(db, ctx, patient_id)


# ---- registration fee, account and statement


@router.post("/api/billing/patients/{patient_id}/registration-fee")
def registration_fee(
    patient_id: PositiveId,
    payload: RegistrationFeeRequest,
    ctx: CurrentUser = Depends(require_billing_collect),
    db: Session = Depends(get_db),
) -> dict:
    get_patient_in_scope(db, ctx, patient_id)
    out = svc.registration_fee_action(db, ctx, patient_id, payload)
    db.commit()
    return out


@router.get("/api/billing/patients/{patient_id}/account-detail")
def account_detail(patient_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return account_service.patient_account(db, ctx, patient_id)


@router.get("/api/billing/patients/{patient_id}/statement")
def statement(
    patient_id: PositiveId,
    date_from: date,
    date_to: date,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
):
    data = account_service.statement(db, ctx, patient_id, date_from, date_to)
    if format == "json":
        return data
    write_audit(
        db, ctx, action="statement.export", entity_type="patient", entity_id=patient_id,
        after={"date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "rows": len(data["rows"])}, patient_id=patient_id,
    )
    db.commit()
    return Response(
        content=account_service.statement_csv(data),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="statement-{data["patient"]["code"]}.csv"'},
    )
