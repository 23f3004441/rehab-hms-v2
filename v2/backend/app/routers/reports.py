"""Home KPI tiles and Branch Reports API router."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, get_current_user, require_permission
from app.core.security import enforce_csrf
from app.db.deps import get_db
from app.schemas.hr_reports import (
    HomeSummaryOut,
    LabHrReportOut,
    OperationsReportOut,
    PharmacyReportOut,
    RevenueReportOut,
)
from app.services import reports_service

router = APIRouter(dependencies=[Depends(enforce_csrf)])


@router.get("/api/home/summary", response_model=HomeSummaryOut)
def api_home_summary(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HomeSummaryOut:
    return reports_service.get_home_summary(db, ctx)


@router.get("/api/reports/revenue", response_model=RevenueReportOut)
def api_report_revenue(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
) -> RevenueReportOut:
    return reports_service.get_revenue_report(db, ctx, date_from=date_from, date_to=date_to)


@router.get("/api/reports/operations", response_model=OperationsReportOut)
def api_report_operations(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
) -> OperationsReportOut:
    return reports_service.get_operations_report(db, ctx, date_from=date_from, date_to=date_to)


@router.get("/api/reports/pharmacy", response_model=PharmacyReportOut)
def api_report_pharmacy(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
) -> PharmacyReportOut:
    return reports_service.get_pharmacy_report(db, ctx, date_from=date_from, date_to=date_to)


@router.get("/api/reports/lab-hr", response_model=LabHrReportOut)
def api_report_lab_hr(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
) -> LabHrReportOut:
    return reports_service.get_lab_hr_report(db, ctx, date_from=date_from, date_to=date_to)
