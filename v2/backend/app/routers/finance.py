"""Billing B-4 endpoints: expenses and payables, day close, billing dashboard and exports."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core import export as export_mod
from app.core.audit import write_audit
from app.core.permissions import CurrentUser, get_current_user, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID, FieldValidationError, validate_money_rupees
from app.db.deps import get_db
from app.schemas.finance import ApprovalRequest, CancelRequest, CategoryCreateRequest, DayCloseRequest, ExpenseBody, ExpensePaymentRequest, ReopenRequest
from app.services import dashboard_service, dayclose_service, expense_service, export_service

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]
require_expenses_view = require_permission("billing.expenses", "view")
require_expenses_edit = require_permission("billing.expenses", "edit")
require_reconcile_view = require_permission("billing.reconcile", "view")
require_reconcile_edit = require_permission("billing.reconcile", "edit")
require_dashboard = require_permission("billing.view", "view")


def _done(db: Session, out):
    db.commit()
    return out


# ---- categories


@router.get("/api/expense-categories")
def list_categories(include_inactive: bool = Query(default=True), ctx: CurrentUser = Depends(require_expenses_view), db: Session = Depends(get_db)) -> list[dict]:
    return expense_service.list_categories(db, ctx, include_inactive=include_inactive)


@router.post("/api/expense-categories", status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreateRequest, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.create_category(db, ctx, payload))


@router.post("/api/expense-categories/{category_id}/deactivate")
def deactivate_category(category_id: PositiveId, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.set_category_active(db, ctx, category_id, False))


@router.post("/api/expense-categories/{category_id}/activate")
def activate_category(category_id: PositiveId, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.set_category_active(db, ctx, category_id, True))


# ---- expenses


@router.get("/api/expenses")
def list_expenses(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(draft|approved|partly_paid|paid|cancelled)$"),
    category_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    q: str | None = Query(default=None, max_length=100),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_expenses_view),
    db: Session = Depends(get_db),
) -> dict:
    return expense_service.list_expenses(db, ctx, status_filter=status_filter, category_id=category_id, q=q, date_from=date_from, date_to=date_to, page=page, page_size=page_size)


@router.post("/api/expenses", status_code=status.HTTP_201_CREATED)
def create_expense(payload: ExpenseBody, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.create_expense(db, ctx, payload))


@router.get("/api/expenses/{expense_id}")
def get_expense(expense_id: PositiveId, ctx: CurrentUser = Depends(require_expenses_view), db: Session = Depends(get_db)) -> dict:
    return expense_service.get_expense(db, ctx, expense_id)


@router.put("/api/expenses/{expense_id}")
def update_expense(expense_id: PositiveId, payload: ExpenseBody, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.update_expense(db, ctx, expense_id, payload))


@router.post("/api/expenses/{expense_id}/approve")
def approve_expense(expense_id: PositiveId, payload: ApprovalRequest, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.approve_expense(db, ctx, expense_id, payload.approver))


@router.post("/api/expenses/{expense_id}/cancel")
def cancel_expense(expense_id: PositiveId, payload: CancelRequest, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.cancel_expense(db, ctx, expense_id, payload))


@router.post("/api/expenses/{expense_id}/payments", status_code=status.HTTP_201_CREATED)
def pay_expense(expense_id: PositiveId, payload: ExpensePaymentRequest, ctx: CurrentUser = Depends(require_expenses_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, expense_service.pay_expense(db, ctx, expense_id, payload))


@router.get("/api/payables")
def payables(
    category_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    q: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(approved|partly_paid)$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    bucket: str | None = Query(default=None, pattern="^(not_due|0-30|31-60|61-90|90\\+)$"),
    ctx: CurrentUser = Depends(require_expenses_view),
    db: Session = Depends(get_db),
) -> dict:
    return expense_service.payables(db, ctx, category_id=category_id, q=q, status_filter=status_filter, date_from=date_from, date_to=date_to, bucket=bucket)


# ---- day close


@router.get("/api/day-close/preview")
def day_close_preview(
    business_date: date, opening_cash_rupees: str | None = Query(default=None, max_length=20),
    ctx: CurrentUser = Depends(require_reconcile_view), db: Session = Depends(get_db),
) -> dict:
    opening = None
    if opening_cash_rupees not in (None, ""):
        try:
            opening = validate_money_rupees(opening_cash_rupees, allow_zero=True, field_label="Opening cash")
        except ValueError as exc:
            raise FieldValidationError({"opening_cash_rupees": str(exc)}) from exc
    return dayclose_service.preview(db, ctx, business_date, opening)


@router.get("/api/day-close")
def day_close_history(
    date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(closed|reopened)$"),
    ctx: CurrentUser = Depends(require_reconcile_view), db: Session = Depends(get_db),
) -> dict:
    return dayclose_service.history(db, ctx, date_from=date_from, date_to=date_to, status_filter=status_filter)


@router.post("/api/day-close", status_code=status.HTTP_201_CREATED)
def close_day(payload: DayCloseRequest, ctx: CurrentUser = Depends(require_reconcile_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, dayclose_service.close_day(db, ctx, payload))


@router.post("/api/day-close/check")
def check_day_close(payload: DayCloseRequest, ctx: CurrentUser = Depends(require_reconcile_view), db: Session = Depends(get_db)) -> dict:
    return dayclose_service.check_counts(db, ctx, payload)


@router.get("/api/day-close/{day_close_id}")
def day_close_report(day_close_id: PositiveId, ctx: CurrentUser = Depends(require_reconcile_view), db: Session = Depends(get_db)) -> dict:
    return dayclose_service.get_close(db, ctx, day_close_id)


@router.post("/api/day-close/{day_close_id}/reopen")
def reopen_day(day_close_id: PositiveId, payload: ReopenRequest, ctx: CurrentUser = Depends(require_reconcile_edit), db: Session = Depends(get_db)) -> dict:
    return _done(db, dayclose_service.reopen_day(db, ctx, day_close_id, payload))


# ---- dashboard


@router.get("/api/billing/dashboard")
def billing_dashboard(
    range_key: str = Query(default="month", alias="range", pattern="^(today|week|month|last_month|custom)$"),
    date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_dashboard), db: Session = Depends(get_db),
) -> dict:
    return dashboard_service.dashboard(db, ctx, range_key, date_from, date_to)


# ---- exports


@router.get("/api/exports/{report}")
def export_report(
    report: str, request: Request,
    file_format: str = Query(default="csv", alias="format", pattern="^(csv|xlsx)$"),
    date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    params = {k: v for k, v in request.query_params.items() if k not in ("format", "date_from", "date_to")}
    for key in ("category_id", "patient_id", "department_id", "corporate_account_id"):
        if key in params:
            params[key] = int(params[key]) if params[key].isdigit() else None
    params["date_from"], params["date_to"] = date_from, date_to
    ds = export_service.build(db, ctx, report, params)
    body = export_mod.to_csv(ds) if file_format == "csv" else export_mod.to_xlsx(ds)
    write_audit(db, ctx, action="export.downloaded", entity_type="export", after={"report": report, "format": file_format, "rows": len(ds.rows)})
    db.commit()
    name = f"{report}-{ds.generated[:10]}.{file_format}"
    return Response(content=body, media_type=export_mod.CSV_TYPE if file_format == "csv" else export_mod.XLSX_TYPE, headers={"Content-Disposition": f'attachment; filename="{name}"'})
