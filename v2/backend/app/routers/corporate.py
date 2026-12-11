"""Billing B-3 endpoints: corporate accounts, contracted rates, linked patients, payments, consolidated invoices, statements."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.permissions import CurrentUser
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.routers.billing import require_billing_collect, require_billing_view, require_catalogue_edit
from app.schemas.corporate import (
    ConsolidatedCreateRequest,
    ConsolidatedPaymentRequest,
    ConsolidatedVoidRequest,
    CorporateAccountRequest,
    CorporatePaymentRequest,
    CorporateRateRequest,
)
from app.services import corporate_service as svc

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


@router.get("/api/corporate/accounts")
def list_accounts(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
) -> list[dict]:
    return svc.list_accounts(db, ctx, q=q, include_inactive=include_inactive)


@router.post("/api/corporate/accounts", status_code=status.HTTP_201_CREATED)
def create_account(payload: CorporateAccountRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)) -> dict:
    out = svc.upsert_account(db, ctx, payload, None)
    db.commit()
    return out


@router.put("/api/corporate/accounts/{account_id}")
def update_account(
    account_id: PositiveId, payload: CorporateAccountRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)
) -> dict:
    out = svc.upsert_account(db, ctx, payload, account_id)
    db.commit()
    return out


@router.get("/api/corporate/accounts/{account_id}")
def account_detail(account_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return svc.account_detail(db, ctx, account_id)


@router.get("/api/corporate/accounts/{account_id}/rates")
def list_rates(account_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> list[dict]:
    return svc.list_rates(db, ctx, account_id)


@router.post("/api/corporate/accounts/{account_id}/rates", status_code=status.HTTP_201_CREATED)
def create_rate(
    account_id: PositiveId, payload: CorporateRateRequest, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)
) -> dict:
    out = svc.create_rate(db, ctx, account_id, payload)
    db.commit()
    return out


@router.put("/api/corporate/accounts/{account_id}/patients/{patient_id}")
def link_patient(account_id: PositiveId, patient_id: PositiveId, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)) -> dict:
    out = svc.link_patient(db, ctx, account_id, patient_id, True)
    db.commit()
    return out


@router.delete("/api/corporate/accounts/{account_id}/patients/{patient_id}")
def unlink_patient(account_id: PositiveId, patient_id: PositiveId, ctx: CurrentUser = Depends(require_catalogue_edit), db: Session = Depends(get_db)) -> dict:
    out = svc.link_patient(db, ctx, account_id, patient_id, False)
    db.commit()
    return out


@router.post("/api/corporate/accounts/{account_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    account_id: PositiveId, payload: CorporatePaymentRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    out = svc.record_corporate_payment(db, ctx, account_id, payload)
    db.commit()
    return out


@router.post("/api/corporate/accounts/{account_id}/consolidated", status_code=status.HTTP_201_CREATED)
def create_consolidated(
    account_id: PositiveId, payload: ConsolidatedCreateRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    out = svc.create_consolidated(db, ctx, account_id, payload)
    db.commit()
    return out


@router.get("/api/corporate/consolidated/{consolidated_id}")
def consolidated_detail(
    consolidated_id: PositiveId,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
):
    data = svc.consolidated_detail(db, ctx, consolidated_id)
    if format == "json":
        return data
    write_audit(db, ctx, action="consolidated.export", entity_type="consolidated_invoice", entity_id=consolidated_id, after={"invoices": len(data["invoices"])})
    db.commit()
    return Response(content=svc.consolidated_csv(data), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{data["code"]}.csv"'})


@router.post("/api/corporate/consolidated/{consolidated_id}/issue")
def issue_consolidated(consolidated_id: PositiveId, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)) -> dict:
    out = svc.issue_consolidated(db, ctx, consolidated_id)
    db.commit()
    return out


@router.post("/api/corporate/consolidated/{consolidated_id}/void")
def void_consolidated(
    consolidated_id: PositiveId, payload: ConsolidatedVoidRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    out = svc.void_consolidated(db, ctx, consolidated_id, payload.reason)
    db.commit()
    return out


@router.post("/api/corporate/consolidated/{consolidated_id}/payments", status_code=status.HTTP_201_CREATED)
def pay_consolidated(
    consolidated_id: PositiveId, payload: ConsolidatedPaymentRequest, ctx: CurrentUser = Depends(require_billing_collect), db: Session = Depends(get_db)
) -> dict:
    out = svc.record_consolidated_payment(db, ctx, consolidated_id, payload)
    db.commit()
    return out


@router.get("/api/corporate/accounts/{account_id}/statement")
def statement(
    account_id: PositiveId,
    date_from: date,
    date_to: date,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
):
    data = svc.statement(db, ctx, account_id, date_from, date_to)
    if format == "json":
        return data
    write_audit(db, ctx, action="corporate_statement.export", entity_type="corporate_account", entity_id=account_id, after={"rows": len(data["rows"])})
    db.commit()
    return Response(content=svc.statement_csv(data), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="corporate-{data["account"]["code"]}.csv"'})
