"""HR Operations API router: self-service attendance/leave/payslips + admin attendance/leave approval/payroll."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, get_current_user, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.schemas.hr_reports import (
    AttendanceMarkRequest,
    AttendanceOut,
    LeaveApproveResponseOut,
    LeaveDecisionRequest,
    LeaveRequestOut,
    PayrollRunCreateRequest,
    PayrollRunOut,
    PayslipLineCreateRequest,
    PayslipOut,
    SalaryStructureCreateRequest,
    SalaryStructureOut,
    SelfLeaveRequestCreate,
)
from app.schemas.patients import OptionItemOut
from app.services import hr_ops_service

router = APIRouter(prefix="/api/hr", dependencies=[Depends(enforce_csrf)])
PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


# ---- Self-service endpoints (any authenticated active staff member) ----


@router.get("/my/attendance", response_model=list[AttendanceOut])
def api_my_attendance(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AttendanceOut]:
    return hr_ops_service.get_my_attendance(db, ctx)


@router.post("/my/check-in", response_model=AttendanceOut)
def api_self_check_in(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttendanceOut:
    return hr_ops_service.self_check_in(db, ctx)


@router.post("/my/check-out", response_model=AttendanceOut)
def api_self_check_out(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttendanceOut:
    return hr_ops_service.self_check_out(db, ctx)


@router.get("/my/leave-options", response_model=list[OptionItemOut])
def api_my_leave_options(
    _ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OptionItemOut]:
    return hr_ops_service.get_leave_options(db)


@router.get("/my/leave-requests", response_model=list[LeaveRequestOut])
def api_my_leave_requests(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LeaveRequestOut]:
    return hr_ops_service.list_my_leave_requests(db, ctx)


@router.post("/my/leave-requests", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED)
def api_submit_my_leave_request(
    payload: SelfLeaveRequestCreate,
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeaveRequestOut:
    return hr_ops_service.submit_my_leave_request(db, ctx, payload)


@router.post("/my/leave-requests/{leave_id}/cancel", response_model=LeaveRequestOut)
def api_cancel_my_leave_request(
    leave_id: PositiveId,
    payload: LeaveDecisionRequest,
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeaveRequestOut:
    return hr_ops_service.cancel_my_leave_request(db, ctx, leave_id, payload)


@router.get("/my/payslips", response_model=list[PayslipOut])
def api_my_payslips(
    ctx: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PayslipOut]:
    return hr_ops_service.get_my_payslips(db, ctx)


# ---- Admin HR endpoints ----


@router.get("/attendance", response_model=list[AttendanceOut])
def api_list_attendance(
    attendance_date: date | None = Query(default=None),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[AttendanceOut]:
    return hr_ops_service.list_branch_attendance(db, ctx, attendance_date)


@router.put("/attendance", response_model=AttendanceOut)
def api_mark_attendance(
    payload: AttendanceMarkRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> AttendanceOut:
    return hr_ops_service.mark_staff_attendance(db, ctx, payload)


@router.post("/leave-requests/{leave_id}/approve", response_model=LeaveApproveResponseOut)
def api_approve_leave_request(
    leave_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LeaveApproveResponseOut:
    return hr_ops_service.approve_leave_request(db, ctx, leave_id)


@router.post("/leave-requests/{leave_id}/reject", response_model=LeaveRequestOut)
def api_reject_leave_request(
    leave_id: PositiveId,
    payload: LeaveDecisionRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LeaveRequestOut:
    return hr_ops_service.reject_leave_request(db, ctx, leave_id, payload)


@router.get("/salary-structures", response_model=list[SalaryStructureOut])
def api_list_salary_structures(
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[SalaryStructureOut]:
    return hr_ops_service.list_salary_structures(db, ctx, staff_id=staff_id)


@router.post("/salary-structures", response_model=SalaryStructureOut, status_code=status.HTTP_201_CREATED)
def api_create_salary_structure(
    payload: SalaryStructureCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> SalaryStructureOut:
    return hr_ops_service.create_salary_structure(db, ctx, payload)


@router.get("/payroll-runs", response_model=list[PayrollRunOut])
def api_list_payroll_runs(
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[PayrollRunOut]:
    return hr_ops_service.list_payroll_runs(db, ctx)


@router.post("/payroll-runs", response_model=PayrollRunOut, status_code=status.HTTP_201_CREATED)
def api_create_payroll_run(
    payload: PayrollRunCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PayrollRunOut:
    return hr_ops_service.create_payroll_run(db, ctx, payload)


@router.get("/payroll-runs/{run_id}", response_model=PayrollRunOut)
def api_get_payroll_run(
    run_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> PayrollRunOut:
    return hr_ops_service.get_payroll_run(db, ctx, run_id)


@router.post("/payroll-runs/{run_id}/finalize", response_model=PayrollRunOut)
def api_finalize_payroll_run(
    run_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PayrollRunOut:
    return hr_ops_service.finalize_payroll_run(db, ctx, run_id)


@router.post("/payslips/{payslip_id}/lines", response_model=PayslipOut)
def api_add_payslip_line(
    payslip_id: PositiveId,
    payload: PayslipLineCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PayslipOut:
    return hr_ops_service.add_payslip_line(db, ctx, payslip_id, payload)


@router.post("/payslips/{payslip_id}/pay", response_model=PayslipOut)
def api_mark_payslip_paid(
    payslip_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PayslipOut:
    return hr_ops_service.mark_payslip_paid(db, ctx, payslip_id)
