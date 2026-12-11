"""Billing B-3 endpoints: receivables ageing, follow-ups and worklists."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import CurrentUser, get_current_user
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.routers.billing import require_billing_view
from app.schemas.corporate import FollowupCreateRequest
from app.services import receivable_service as svc

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


def require_followup_access(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if ctx.has_permission("billing.collect", "edit") or ctx.has_permission("billing.reconcile", "edit"):
        return ctx
    raise AppError(status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED", "Missing permission billing.collect (edit)")


@router.get("/api/receivables")
def receivables(
    bucket: str | None = Query(default=None, pattern="^(0-30|31-60|61-90|90\\+)$"),
    department_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    corporate_account_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    billed_to: str | None = Query(default=None, pattern="^(patient|corporate)$"),
    q: str | None = Query(default=None, max_length=100),
    format: str = Query(default="json", pattern="^(json|csv)$"),
    ctx: CurrentUser = Depends(require_billing_view),
    db: Session = Depends(get_db),
):
    data = svc.receivables(db, ctx, bucket=bucket, department_id=department_id, corporate_account_id=corporate_account_id, q=q, billed_to=billed_to)
    if format == "json":
        return data
    write_audit(db, ctx, action="receivables.export", entity_type="receivables", after={"rows": len(data["rows"]), "bucket": bucket, "total_outstanding_paise": data["total_outstanding_paise"]})
    db.commit()
    return Response(
        content=svc.receivables_csv(data), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="receivables.csv"'},
    )


@router.get("/api/receivables/filters")
def receivable_filters(ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return {"departments": svc.department_options(db, ctx), "buckets": list(svc.BUCKETS)}


@router.get("/api/receivables/worklists")
def worklists(ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> dict:
    return svc.followup_worklists(db, ctx)


@router.get("/api/receivables/invoices/{invoice_id}/followups")
def list_followups(invoice_id: PositiveId, ctx: CurrentUser = Depends(require_billing_view), db: Session = Depends(get_db)) -> list[dict]:
    return svc.list_followups(db, ctx, invoice_id)


@router.post("/api/receivables/followups", status_code=status.HTTP_201_CREATED)
def create_followup(payload: FollowupCreateRequest, ctx: CurrentUser = Depends(require_followup_access), db: Session = Depends(get_db)) -> dict:
    out = svc.create_followup(db, ctx, payload)
    db.commit()
    return out
