"""Billing B-3 endpoints: package catalogue, sale, purchases, session use reversal, renewal, unused refund."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.routers.billing import require_billing_collect, require_billing_view, require_catalogue_edit
from app.schemas.packages import PackageSaleRequest, PackageUpsertRequest, RefundUnusedRequest, ReverseUseRequest
from app.services import package_service as svc
from app.services.patient_service import get_patient_in_scope

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


@router.get("/api/packages")
def list_packages(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> list[dict]:
    return svc.list_packages(db, ctx, q=q, include_inactive=include_inactive)


@router.post("/api/packages", status_code=status.HTTP_201_CREATED)
def create_package(payload: PackageUpsertRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)) -> dict:
    out = svc.upsert_package(db, ctx, payload, None)
    db.commit()
    return out


@router.put("/api/packages/{package_id}")
def update_package(
    package_id: PositiveId, payload: PackageUpsertRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)
) -> dict:
    out = svc.upsert_package(db, ctx, payload, package_id)
    db.commit()
    return out


@router.post("/api/packages/sales", status_code=status.HTTP_201_CREATED)
def sell_package(payload: PackageSaleRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)) -> dict:
    get_patient_in_scope(db, ctx, payload.patient_id)
    out = svc.sell_package(db, ctx, payload)
    db.commit()
    return out


@router.get("/api/packages/purchases")
def list_purchases(
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(pending_payment|active|completed|expired|cancelled|refunded)$"),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> dict:
    out = svc.list_purchases(db, ctx, patient_id=patient_id, status_filter=status_filter, q=q, page=page, page_size=page_size)
    db.commit()
    return out


@router.get("/api/packages/purchases/{purchase_id}")
def purchase_detail(purchase_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    out = svc.purchase_detail(db, ctx, purchase_id)
    db.commit()
    return out


@router.get("/api/packages/patients/{patient_id}")
def patient_packages(patient_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    out = svc.patient_packages(db, ctx, patient_id)
    db.commit()
    return out


@router.post("/api/packages/uses/{use_id}/reverse")
def reverse_use(use_id: PositiveId, payload: ReverseUseRequest, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    out = svc.reverse_use(db, ctx, use_id, payload)
    db.commit()
    return out


@router.post("/api/packages/purchases/{purchase_id}/renew", status_code=status.HTTP_201_CREATED)
def renew(purchase_id: PositiveId, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)) -> dict:
    out = svc.renew_purchase(db, ctx, purchase_id)
    db.commit()
    return out


@router.post("/api/packages/purchases/{purchase_id}/refund-unused")
def refund_unused(
    purchase_id: PositiveId, payload: RefundUnusedRequest, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)
) -> dict:
    out = svc.refund_unused(db, ctx, purchase_id, payload)
    db.commit()
    return out
