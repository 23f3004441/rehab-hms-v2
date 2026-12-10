"""Billing API router: invoices, payments, advances, dues, refunds, waivers, day close, receipts."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, require_approval, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import InvoiceStatus, PaymentKind, PaymentStatus
from app.schemas.billing import (
    AdvanceApplyOut,
    AdvanceApplyRequest,
    BillingOptionsOut,
    DayCloseCreateRequest,
    DayClosePreviewOut,
    DayCloseRecordOut,
    DayCloseReopenRequest,
    DuesWaiverCreateRequest,
    DuesWaiverOut,
    DuesWaiverPageOut,
    InvoiceAddLineRequest,
    InvoiceCreateRequest,
    InvoiceDetailOut,
    InvoicePageOut,
    InvoiceVoidRequest,
    PatientBillingSummaryOut,
    PatientDuesPageOut,
    PatientDuesRowOut,
    PaymentAllocateRequest,
    PaymentCreateRequest,
    PaymentOut,
    PaymentPageOut,
    PaymentReverseRequest,
    ReceiptOut,
    RefundCreateRequest,
    RefundOut,
    RefundPageOut,
)
from app.services import billing_service

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


@router.get("/api/billing/options", response_model=BillingOptionsOut)
def api_billing_options(
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> BillingOptionsOut:
    return billing_service.get_billing_options(db, ctx)


@router.get("/api/billing/patients/search", response_model=list[PatientDuesRowOut])
def api_billing_patient_search(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> list[PatientDuesRowOut]:
    return billing_service.search_billing_patients(db, ctx, q)


@router.get("/api/billing/patients/{patient_id}/summary", response_model=PatientBillingSummaryOut)
def api_patient_billing_summary(
    patient_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> PatientBillingSummaryOut:
    return billing_service.get_patient_billing_summary(db, ctx, patient_id)


@router.post(
    "/api/billing/patients/{patient_id}/registration-fee",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def api_bill_registration_fee(
    patient_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.bill_registration_fee(db, ctx, patient_id)


@router.get("/api/billing/dues", response_model=PatientDuesPageOut)
def api_list_patient_dues(
    q: str | None = Query(default=None, max_length=100),
    dues_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> PatientDuesPageOut:
    return billing_service.list_patient_dues(
        db, ctx, q=q, dues_only=dues_only, page=page, page_size=page_size
    )


@router.get("/api/billing/invoices", response_model=InvoicePageOut)
def api_list_invoices(
    q: str | None = Query(default=None, max_length=100),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    episode_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    unpaid_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> InvoicePageOut:
    return billing_service.list_invoices(
        db,
        ctx,
        q=q,
        patient_id=patient_id,
        episode_id=episode_id,
        status_filter=status_filter,
        unpaid_only=unpaid_only,
        page=page,
        page_size=page_size,
    )


@router.post("/api/billing/invoices", response_model=InvoiceDetailOut, status_code=status.HTTP_201_CREATED)
def api_create_invoice(
    payload: InvoiceCreateRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.create_invoice(db, ctx, payload)


@router.get("/api/billing/invoices/{invoice_id}", response_model=InvoiceDetailOut)
def api_get_invoice(
    invoice_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.get_invoice_detail(db, ctx, invoice_id)


@router.post("/api/billing/invoices/{invoice_id}/lines", response_model=InvoiceDetailOut)
def api_add_invoice_line(
    invoice_id: PositiveId,
    payload: InvoiceAddLineRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.add_invoice_line_api(db, ctx, invoice_id, payload)


@router.delete("/api/billing/invoices/{invoice_id}/lines/{line_id}", response_model=InvoiceDetailOut)
def api_remove_invoice_line(
    invoice_id: PositiveId,
    line_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.remove_draft_invoice_line(db, ctx, invoice_id, line_id)


@router.post("/api/billing/invoices/{invoice_id}/issue", response_model=InvoiceDetailOut)
def api_issue_invoice(
    invoice_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.issue_invoice(db, ctx, invoice_id)


@router.post("/api/billing/invoices/{invoice_id}/void", response_model=InvoiceDetailOut)
def api_void_invoice(
    invoice_id: PositiveId,
    payload: InvoiceVoidRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> InvoiceDetailOut:
    return billing_service.void_invoice(db, ctx, invoice_id, payload)


@router.get("/api/billing/invoices/{invoice_id}/receipt", response_model=ReceiptOut)
def api_invoice_receipt(
    invoice_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> ReceiptOut:
    return billing_service.get_invoice_receipt(db, ctx, invoice_id)


@router.get("/api/billing/payments", response_model=PaymentPageOut)
def api_list_payments(
    q: str | None = Query(default=None, max_length=100),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    kind_filter: PaymentKind | None = Query(default=None, alias="kind"),
    status_filter: PaymentStatus | None = Query(default=None, alias="status"),
    business_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> PaymentPageOut:
    return billing_service.list_payments(
        db,
        ctx,
        q=q,
        patient_id=patient_id,
        kind_filter=kind_filter,
        status_filter=status_filter,
        business_date=business_date,
        page=page,
        page_size=page_size,
    )


@router.post("/api/billing/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def api_record_payment(
    payload: PaymentCreateRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> PaymentOut:
    return billing_service.record_payment(db, ctx, payload)


@router.post("/api/billing/payments/{payment_id}/allocate", response_model=PaymentOut)
def api_allocate_payment(
    payment_id: PositiveId,
    payload: PaymentAllocateRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> PaymentOut:
    return billing_service.allocate_payment(db, ctx, payment_id, payload)


@router.post("/api/billing/payments/{payment_id}/reverse", response_model=PaymentOut)
def api_reverse_payment(
    payment_id: PositiveId,
    payload: PaymentReverseRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> PaymentOut:
    return billing_service.reverse_payment(db, ctx, payment_id, payload)


@router.get("/api/billing/payments/{payment_id}/receipt", response_model=ReceiptOut)
def api_payment_receipt(
    payment_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> ReceiptOut:
    return billing_service.get_payment_receipt(db, ctx, payment_id)


@router.post("/api/billing/advance/apply", response_model=AdvanceApplyOut)
def api_apply_advance(
    payload: AdvanceApplyRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> AdvanceApplyOut:
    return billing_service.apply_advance_deposit(db, ctx, payload)


@router.get("/api/billing/refunds", response_model=RefundPageOut)
def api_list_refunds(
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> RefundPageOut:
    return billing_service.list_refunds(db, ctx, patient_id=patient_id, page=page, page_size=page_size)


@router.post("/api/billing/refunds", response_model=RefundOut, status_code=status.HTTP_201_CREATED)
def api_create_refund(
    payload: RefundCreateRequest,
    ctx: CurrentUser = Depends(require_approval("approve.refund")),
    db: Session = Depends(get_db),
) -> RefundOut:
    return billing_service.create_refund(db, ctx, payload)


@router.get("/api/billing/refunds/{refund_id}/receipt", response_model=ReceiptOut)
def api_refund_receipt(
    refund_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> ReceiptOut:
    return billing_service.get_refund_receipt(db, ctx, refund_id)


@router.get("/api/billing/waivers", response_model=DuesWaiverPageOut)
def api_list_waivers(
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    episode_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> DuesWaiverPageOut:
    return billing_service.list_dues_waivers(
        db, ctx, patient_id=patient_id, episode_id=episode_id, page=page, page_size=page_size
    )


@router.post("/api/billing/waivers", response_model=DuesWaiverOut, status_code=status.HTTP_201_CREATED)
def api_create_waiver(
    payload: DuesWaiverCreateRequest,
    ctx: CurrentUser = Depends(require_approval("approve.waive_dues")),
    db: Session = Depends(get_db),
) -> DuesWaiverOut:
    return billing_service.create_dues_waiver(db, ctx, payload)


@router.get("/api/billing/day-close", response_model=DayClosePreviewOut)
def api_get_day_close(
    business_date: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("billing.collect", "view")),
    db: Session = Depends(get_db),
) -> DayClosePreviewOut:
    return billing_service.get_day_close_preview(db, ctx, business_date=business_date)


@router.post("/api/billing/day-close", response_model=DayCloseRecordOut, status_code=status.HTTP_201_CREATED)
def api_close_day(
    payload: DayCloseCreateRequest,
    ctx: CurrentUser = Depends(require_permission("billing.collect", "edit")),
    db: Session = Depends(get_db),
) -> DayCloseRecordOut:
    return billing_service.close_business_day(db, ctx, payload)


@router.post("/api/billing/day-close/{day_close_id}/reopen", response_model=DayCloseRecordOut)
def api_reopen_day(
    day_close_id: PositiveId,
    payload: DayCloseReopenRequest,
    ctx: CurrentUser = Depends(require_approval("approve.reopen_day")),
    db: Session = Depends(get_db),
) -> DayCloseRecordOut:
    return billing_service.reopen_business_day(db, ctx, day_close_id, payload)
