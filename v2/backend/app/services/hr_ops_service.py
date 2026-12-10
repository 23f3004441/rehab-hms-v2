"""HR Operations service: self-service attendance & leave, admin attendance roster, leave approvals, salary & payroll."""
from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError
from app.models.clinical import Appointment
from app.models.enums import (
    AppointmentStatus,
    AttendanceStatus,
    LeaveRequestStatus,
    PayrollRunStatus,
    PayslipLineKind,
    PayslipStatus,
    RefListKey,
    StaffStatus,
)
from app.models.foundation import RefItem, Staff, StaffBranch
from app.models.patients import Patient
from app.models.staff_ops import Attendance, LeaveRequest, PayrollRun, Payslip, PayslipLine, SalaryStructure
from app.schemas.admin import paise_to_rupees_str, resolve_paise
from app.schemas.hr_reports import (
    AttendanceMarkRequest,
    AttendanceOut,
    LeaveApproveResponseOut,
    LeaveDecisionRequest,
    LeaveRequestOut,
    PayrollRunCreateRequest,
    PayrollRunOut,
    PayslipLineCreateRequest,
    PayslipLineOut,
    PayslipOut,
    SalaryStructureCreateRequest,
    SalaryStructureOut,
    SelfLeaveRequestCreate,
)
from app.schemas.patients import OptionItemOut
from app.services.availability import branch_today_local, utc_to_local


def _ensure_branch_staff(db: Session, branch_id: int, staff_id: int) -> Staff:
    st = db.scalar(
        select(Staff)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(Staff.id == staff_id, StaffBranch.branch_id == branch_id)
    )
    if st is None:
        raw = db.get(Staff, staff_id)
        if raw is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found.")
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_IN_BRANCH", "Staff member does not belong to this branch.")
    return st


def _dates_overlap(f1: date, t1: date | None, f2: date, t2: date | None) -> bool:
    return (t1 is None or f2 <= t1) and (t2 is None or f1 <= t2)


def _attendance_out(st: Staff, att: Attendance | None, target_date: date) -> AttendanceOut:
    return AttendanceOut(
        id=att.id if att else None,
        staff_id=st.id,
        staff_code=st.code,
        staff_name=st.full_name,
        designation=st.designation,
        attendance_date=att.attendance_date if att else target_date,
        status=AttendanceStatus(att.status) if att else None,
        check_in=ensure_utc(att.check_in) if att else None,
        check_out=ensure_utc(att.check_out) if att else None,
    )


def get_my_attendance(db: Session, ctx: CurrentUser) -> list[AttendanceOut]:
    st = db.get(Staff, ctx.staff_id)
    assert st is not None
    rows = db.scalars(
        select(Attendance)
        .where(Attendance.staff_id == ctx.staff_id)
        .order_by(Attendance.attendance_date.desc())
        .limit(31)
    ).all()
    return [_attendance_out(st, r, r.attendance_date) for r in rows]


def self_check_in(db: Session, ctx: CurrentUser) -> AttendanceOut:
    today = branch_today_local(ctx.branch_timezone)
    st = db.get(Staff, ctx.staff_id)
    assert st is not None
    existing = db.scalar(
        select(Attendance).where(Attendance.staff_id == ctx.staff_id, Attendance.attendance_date == today)
    )
    now = utc_now()
    if existing is not None:
        if existing.check_in is not None:
            raise AppError(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_IN", "You have already checked in today.")
        before = {"status": existing.status, "check_in": None}
        existing.check_in = now
        existing.status = AttendanceStatus.PRESENT.value
        existing.updated_by_staff_id = ctx.staff_id
        att = existing
    else:
        before = None
        att = Attendance(
            staff_id=ctx.staff_id,
            attendance_date=today,
            check_in=now,
            status=AttendanceStatus.PRESENT.value,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(att)
        db.flush()

    write_audit(
        db,
        ctx,
        action="attendance.self_check_in",
        entity_type="attendance",
        entity_id=att.id,
        before=before,
        after={"attendance_date": today.isoformat(), "status": att.status, "check_in": now.isoformat()},
    )
    db.commit()
    return _attendance_out(st, att, today)


def self_check_out(db: Session, ctx: CurrentUser) -> AttendanceOut:
    today = branch_today_local(ctx.branch_timezone)
    st = db.get(Staff, ctx.staff_id)
    assert st is not None
    att = db.scalar(
        select(Attendance).where(Attendance.staff_id == ctx.staff_id, Attendance.attendance_date == today)
    )
    if att is None or att.check_in is None:
        raise AppError(status.HTTP_409_CONFLICT, "NOT_CHECKED_IN", "Check in first before checking out.")
    if att.check_out is not None:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_OUT", "You have already checked out today.")

    now = utc_now()
    before = {"check_out": None}
    att.check_out = now
    att.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="attendance.self_check_out",
        entity_type="attendance",
        entity_id=att.id,
        before=before,
        after={"attendance_date": today.isoformat(), "check_out": now.isoformat()},
    )
    db.commit()
    return _attendance_out(st, att, today)


def list_branch_attendance(db: Session, ctx: CurrentUser, target_date: date | None) -> list[AttendanceOut]:
    d = target_date or branch_today_local(ctx.branch_timezone)
    staff_rows = db.scalars(
        select(Staff)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(StaffBranch.branch_id == ctx.branch_id, Staff.status == StaffStatus.ACTIVE.value)
        .order_by(Staff.full_name.asc(), Staff.id.asc())
    ).all()
    staff_ids = [s.id for s in staff_rows]
    att_map = {
        a.staff_id: a
        for a in db.scalars(
            select(Attendance).where(Attendance.staff_id.in_(staff_ids), Attendance.attendance_date == d)
        ).all()
    } if staff_ids else {}
    return [_attendance_out(st, att_map.get(st.id), d) for st in staff_rows]


def mark_staff_attendance(db: Session, ctx: CurrentUser, payload: AttendanceMarkRequest) -> AttendanceOut:
    st = _ensure_branch_staff(db, ctx.branch_id, payload.staff_id)
    tz = ZoneInfo(ctx.branch_timezone)

    def _to_utc(hhmm: str | None) -> datetime | None:
        if not hhmm:
            return None
        t = time.fromisoformat(hhmm)
        return datetime.combine(payload.attendance_date, t, tzinfo=tz).astimezone(timezone.utc)

    ci_utc = _to_utc(payload.check_in_time)
    co_utc = _to_utc(payload.check_out_time)

    att = db.scalar(
        select(Attendance).where(
            Attendance.staff_id == st.id,
            Attendance.attendance_date == payload.attendance_date,
        )
    )
    if att is None:
        before = None
        att = Attendance(
            staff_id=st.id,
            attendance_date=payload.attendance_date,
            status=payload.status.value,
            check_in=ci_utc,
            check_out=co_utc,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(att)
        db.flush()
    else:
        before = {
            "status": att.status,
            "check_in": ensure_utc(att.check_in).isoformat() if att.check_in else None,
            "check_out": ensure_utc(att.check_out).isoformat() if att.check_out else None,
        }
        att.status = payload.status.value
        if payload.check_in_time is not None:
            att.check_in = ci_utc
        if payload.check_out_time is not None:
            att.check_out = co_utc
        att.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="attendance.mark",
        entity_type="attendance",
        entity_id=att.id,
        before=before,
        after={
            "staff_id": st.id,
            "attendance_date": payload.attendance_date.isoformat(),
            "status": att.status,
        },
    )
    db.commit()
    return _attendance_out(st, att, payload.attendance_date)


# ---- Self-service Leave Requests & Admin Approvals ----


def get_leave_options(db: Session) -> list[OptionItemOut]:
    rows = db.scalars(
        select(RefItem)
        .where(RefItem.list_key == RefListKey.LEAVE_TYPE.value, RefItem.is_active.is_(True))
        .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
    ).all()
    return [OptionItemOut(value=r.value, label=r.label) for r in rows]


def _leave_req_to_out(db: Session, rows: list[LeaveRequest]) -> list[LeaveRequestOut]:
    if not rows:
        return []
    sids = {r.staff_id for r in rows} | {r.decided_by_staff_id for r in rows if r.decided_by_staff_id}
    smap = {s.id: s for s in db.scalars(select(Staff).where(Staff.id.in_(sids))).all()}
    out: list[LeaveRequestOut] = []
    for r in rows:
        st = smap[r.staff_id]
        dec = smap.get(r.decided_by_staff_id) if r.decided_by_staff_id else None
        out.append(
            LeaveRequestOut(
                id=r.id,
                staff_id=r.staff_id,
                staff_code=st.code,
                staff_name=st.full_name,
                leave_type_value=r.leave_type_value,
                from_date=r.from_date,
                to_date=r.to_date,
                status=LeaveRequestStatus(r.status),
                reason=r.reason,
                decided_by_staff_name=dec.full_name if dec else None,
                decided_at=ensure_utc(r.decided_at),
            )
        )
    return out


def list_my_leave_requests(db: Session, ctx: CurrentUser) -> list[LeaveRequestOut]:
    rows = db.scalars(
        select(LeaveRequest)
        .where(LeaveRequest.staff_id == ctx.staff_id)
        .order_by(LeaveRequest.from_date.desc(), LeaveRequest.id.desc())
        .limit(50)
    ).all()
    return _leave_req_to_out(db, rows)


def submit_my_leave_request(db: Session, ctx: CurrentUser, payload: SelfLeaveRequestCreate) -> LeaveRequestOut:
    ref_rows = db.scalars(
        select(RefItem).where(RefItem.list_key == RefListKey.LEAVE_TYPE.value, RefItem.is_active.is_(True))
    ).all()
    ref_map = {r.value.strip().lower(): r.value for r in ref_rows}
    canonical_type = ref_map.get(payload.leave_type_value.strip().lower())
    if canonical_type is None:
        raise FieldValidationError({"leave_type_value": f"Unknown or inactive leave type: {payload.leave_type_value!r}."})

    overlap = db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.staff_id == ctx.staff_id,
            LeaveRequest.status.in_([LeaveRequestStatus.REQUESTED.value, LeaveRequestStatus.APPROVED.value]),
            LeaveRequest.from_date <= payload.to_date,
            LeaveRequest.to_date >= payload.from_date,
        )
    )
    if overlap is not None:
        raise AppError(status.HTTP_409_CONFLICT, "LEAVE_OVERLAP", "Leave dates overlap with an existing requested or approved leave.")

    row = LeaveRequest(
        staff_id=ctx.staff_id,
        leave_type_value=canonical_type,
        from_date=payload.from_date,
        to_date=payload.to_date,
        status=LeaveRequestStatus.REQUESTED.value,
        reason=payload.reason,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        ctx,
        action="leave_request.submit",
        entity_type="leave_request",
        entity_id=row.id,
        after={
            "leave_type_value": row.leave_type_value,
            "from_date": row.from_date.isoformat(),
            "to_date": row.to_date.isoformat(),
            "status": row.status,
        },
        reason=payload.reason,
    )
    db.commit()
    return _leave_req_to_out(db, [row])[0]


def cancel_my_leave_request(db: Session, ctx: CurrentUser, leave_id: int, payload: LeaveDecisionRequest) -> LeaveRequestOut:
    row = db.scalar(select(LeaveRequest).where(LeaveRequest.id == leave_id, LeaveRequest.staff_id == ctx.staff_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_NOT_FOUND", "Leave request not found.")
    if row.status != LeaveRequestStatus.REQUESTED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only pending leave requests can be cancelled here.")
    before = {"status": row.status}
    row.status = LeaveRequestStatus.CANCELLED.value
    row.reason = f"{row.reason or ''} [Cancelled: {payload.reason}]".strip()
    row.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="leave_request.self_cancel",
        entity_type="leave_request",
        entity_id=row.id,
        before=before,
        after={"status": row.status},
        reason=payload.reason,
    )
    db.commit()
    return _leave_req_to_out(db, [row])[0]


def approve_leave_request(db: Session, ctx: CurrentUser, leave_id: int) -> LeaveApproveResponseOut:
    row = db.scalar(
        select(LeaveRequest)
        .join(StaffBranch, StaffBranch.staff_id == LeaveRequest.staff_id)
        .where(LeaveRequest.id == leave_id, StaffBranch.branch_id == ctx.branch_id)
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_NOT_FOUND", "Leave request not found.")
    if row.status != LeaveRequestStatus.REQUESTED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only requested leave entries can be approved.")

    overlap = db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.id != row.id,
            LeaveRequest.staff_id == row.staff_id,
            LeaveRequest.status == LeaveRequestStatus.APPROVED.value,
            LeaveRequest.from_date <= row.to_date,
            LeaveRequest.to_date >= row.from_date,
        )
    )
    if overlap is not None:
        raise AppError(status.HTTP_409_CONFLICT, "LEAVE_OVERLAP", "Dates overlap with an already approved leave.")

    now = utc_now()
    before = {"status": row.status}
    row.status = LeaveRequestStatus.APPROVED.value
    row.decided_by_staff_id = ctx.staff_id
    row.decided_at = now
    row.updated_by_staff_id = ctx.staff_id

    tz = ZoneInfo(ctx.branch_timezone)
    win_start = datetime.combine(row.from_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    win_end = (datetime.combine(row.to_date, time.min, tzinfo=tz) + timedelta(days=1)).astimezone(timezone.utc)
    clash_rows = db.execute(
        select(Appointment, Patient.full_name)
        .join(Patient, Patient.id == Appointment.patient_id)
        .where(
            Appointment.branch_id == ctx.branch_id,
            Appointment.staff_id == row.staff_id,
            Appointment.status.in_([AppointmentStatus.BOOKED.value, AppointmentStatus.ARRIVED.value]),
            Appointment.starts_at >= win_start,
            Appointment.starts_at < win_end,
        )
        .order_by(Appointment.starts_at.asc())
    ).all()
    clashes = [
        {
            "appointment_id": appt.id,
            "code": appt.code,
            "patient_name": pt_name,
            "local_date": utc_to_local(appt.starts_at, ctx.branch_timezone).date().isoformat(),
            "local_start_time": utc_to_local(appt.starts_at, ctx.branch_timezone).strftime("%H:%M"),
            "local_end_time": utc_to_local(appt.ends_at, ctx.branch_timezone).strftime("%H:%M"),
        }
        for appt, pt_name in clash_rows
    ]

    write_audit(
        db,
        ctx,
        action="leave_request.approve",
        entity_type="leave_request",
        entity_id=row.id,
        before=before,
        after={"status": row.status, "clashes_count": len(clashes)},
    )
    db.commit()
    return LeaveApproveResponseOut(leave=_leave_req_to_out(db, [row])[0], clashing_appointments=clashes)


def reject_leave_request(db: Session, ctx: CurrentUser, leave_id: int, payload: LeaveDecisionRequest) -> LeaveRequestOut:
    row = db.scalar(
        select(LeaveRequest)
        .join(StaffBranch, StaffBranch.staff_id == LeaveRequest.staff_id)
        .where(LeaveRequest.id == leave_id, StaffBranch.branch_id == ctx.branch_id)
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_NOT_FOUND", "Leave request not found.")
    if row.status != LeaveRequestStatus.REQUESTED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only requested leave entries can be rejected.")

    now = utc_now()
    before = {"status": row.status, "reason": row.reason}
    row.status = LeaveRequestStatus.REJECTED.value
    row.decided_by_staff_id = ctx.staff_id
    row.decided_at = now
    row.reason = f"{row.reason or ''} [Rejected: {payload.reason}]".strip()
    row.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="leave_request.reject",
        entity_type="leave_request",
        entity_id=row.id,
        before=before,
        after={"status": row.status},
        reason=payload.reason,
    )
    db.commit()
    return _leave_req_to_out(db, [row])[0]


# ---- Salary Structures & Payroll ----


def list_salary_structures(db: Session, ctx: CurrentUser, *, staff_id: int | None = None) -> list[SalaryStructureOut]:
    stmt = (
        select(SalaryStructure, Staff)
        .join(Staff, Staff.id == SalaryStructure.staff_id)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(StaffBranch.branch_id == ctx.branch_id)
    )
    if staff_id is not None:
        stmt = stmt.where(SalaryStructure.staff_id == staff_id)
    rows = db.execute(stmt.order_by(Staff.full_name.asc(), SalaryStructure.valid_from.desc())).all()
    return [
        SalaryStructureOut(
            id=ss.id,
            staff_id=ss.staff_id,
            staff_code=st.code,
            staff_name=st.full_name,
            base_paise=ss.base_paise,
            base_rupees=paise_to_rupees_str(ss.base_paise),
            valid_from=ss.valid_from,
            valid_to=ss.valid_to,
        )
        for ss, st in rows
    ]


def create_salary_structure(db: Session, ctx: CurrentUser, payload: SalaryStructureCreateRequest) -> SalaryStructureOut:
    st = _ensure_branch_staff(db, ctx.branch_id, payload.staff_id)
    base_paise = resolve_paise(paise=payload.base_paise, rupees=payload.base_rupees, field_label="Base salary", required=True)
    assert base_paise is not None

    existing = db.scalars(
        select(SalaryStructure).where(SalaryStructure.staff_id == st.id).order_by(SalaryStructure.valid_from.asc())
    ).all()
    for prev in existing:
        if prev.valid_to is None and prev.valid_from < payload.valid_from:
            prev.valid_to = payload.valid_from - timedelta(days=1)
            prev.updated_by_staff_id = ctx.staff_id
        elif _dates_overlap(prev.valid_from, prev.valid_to, payload.valid_from, payload.valid_to):
            raise AppError(
                status.HTTP_409_CONFLICT,
                "SALARY_OVERLAP",
                "Salary structure dates overlap with an existing salary record for this staff member.",
            )

    row = SalaryStructure(
        staff_id=st.id,
        base_paise=base_paise,
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = SalaryStructureOut(
        id=row.id,
        staff_id=st.id,
        staff_code=st.code,
        staff_name=st.full_name,
        base_paise=row.base_paise,
        base_rupees=paise_to_rupees_str(row.base_paise),
        valid_from=row.valid_from,
        valid_to=row.valid_to,
    )
    write_audit(db, ctx, action="salary_structure.create", entity_type="salary_structure", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


def _payslips_to_out(db: Session, payslips: list[Payslip], run_map: dict[int, PayrollRun]) -> list[PayslipOut]:
    if not payslips:
        return []
    ps_ids = [ps.id for ps in payslips]
    st_ids = {ps.staff_id for ps in payslips}
    st_map = {s.id: s for s in db.scalars(select(Staff).where(Staff.id.in_(st_ids))).all()}
    lines_by_ps: dict[int, list[PayslipLine]] = {}
    for ln in db.scalars(select(PayslipLine).where(PayslipLine.payslip_id.in_(ps_ids)).order_by(PayslipLine.id.asc())).all():
        lines_by_ps.setdefault(ln.payslip_id, []).append(ln)

    out: list[PayslipOut] = []
    for ps in payslips:
        st = st_map[ps.staff_id]
        run = run_map[ps.run_id]
        lines = lines_by_ps.get(ps.id, [])
        allow_p = sum(l.amount_paise for l in lines if l.kind == PayslipLineKind.ALLOWANCE.value)
        deduct_p = sum(l.amount_paise for l in lines if l.kind == PayslipLineKind.DEDUCTION.value)
        out.append(
            PayslipOut(
                id=ps.id,
                run_id=ps.run_id,
                month=run.month,
                run_status=PayrollRunStatus(run.status),
                staff_id=ps.staff_id,
                staff_code=st.code,
                staff_name=st.full_name,
                base_paise=ps.base_paise,
                base_rupees=paise_to_rupees_str(ps.base_paise),
                allowances_paise=allow_p,
                allowances_rupees=paise_to_rupees_str(allow_p),
                deductions_paise=deduct_p,
                deductions_rupees=paise_to_rupees_str(deduct_p),
                net_paise=ps.net_paise,
                net_rupees=paise_to_rupees_str(ps.net_paise),
                status=PayslipStatus(ps.status),
                paid_at=ensure_utc(ps.paid_at),
                lines=[
                    PayslipLineOut(
                        id=l.id,
                        kind=PayslipLineKind(l.kind),
                        label=l.label,
                        amount_paise=l.amount_paise,
                        amount_rupees=paise_to_rupees_str(l.amount_paise),
                    )
                    for l in lines
                ],
            )
        )
    return out


def _payroll_run_to_out(db: Session, run: PayrollRun, *, include_payslips: bool = True) -> PayrollRunOut:
    runner = db.get(Staff, run.run_by_staff_id)
    slips = db.scalars(select(Payslip).where(Payslip.run_id == run.id).order_by(Payslip.id.asc())).all()
    total_base = sum(s.base_paise for s in slips)
    total_net = sum(s.net_paise for s in slips)
    paid_cnt = sum(1 for s in slips if s.status == PayslipStatus.PAID.value)
    return PayrollRunOut(
        id=run.id,
        branch_id=run.branch_id,
        month=run.month,
        status=PayrollRunStatus(run.status),
        run_by_staff_name=runner.full_name if runner else "Staff",
        created_at=ensure_utc(run.created_at) or utc_now(),
        staff_count=len(slips),
        total_base_paise=total_base,
        total_base_rupees=paise_to_rupees_str(total_base),
        total_net_paise=total_net,
        total_net_rupees=paise_to_rupees_str(total_net),
        paid_count=paid_cnt,
        payslips=_payslips_to_out(db, slips, {run.id: run}) if include_payslips else [],
    )


def list_payroll_runs(db: Session, ctx: CurrentUser) -> list[PayrollRunOut]:
    runs = db.scalars(
        select(PayrollRun)
        .where(PayrollRun.branch_id == ctx.branch_id)
        .order_by(PayrollRun.month.desc(), PayrollRun.id.desc())
        .limit(24)
    ).all()
    return [_payroll_run_to_out(db, r, include_payslips=False) for r in runs]


def get_payroll_run(db: Session, ctx: CurrentUser, run_id: int) -> PayrollRunOut:
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == run_id, PayrollRun.branch_id == ctx.branch_id))
    if run is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYROLL_RUN_NOT_FOUND", "Payroll run not found.")
    return _payroll_run_to_out(db, run, include_payslips=True)


def create_payroll_run(db: Session, ctx: CurrentUser, payload: PayrollRunCreateRequest) -> PayrollRunOut:
    existing = db.scalar(
        select(PayrollRun).where(PayrollRun.branch_id == ctx.branch_id, PayrollRun.month == payload.month)
    )
    if existing is not None:
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_PAYROLL_RUN", f"Payroll run for {payload.month} already exists.")

    year, mon = map(int, payload.month.split("-"))
    days_in_month = calendar.monthrange(year, mon)[1]
    m_start = date(year, mon, 1)
    m_end = date(year, mon, days_in_month)

    staff_rows = db.scalars(
        select(Staff)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(StaffBranch.branch_id == ctx.branch_id, Staff.status == StaffStatus.ACTIVE.value)
        .order_by(Staff.id.asc())
    ).all()

    run = PayrollRun(
        branch_id=ctx.branch_id,
        month=payload.month,
        status=PayrollRunStatus.DRAFT.value,
        run_by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(run)
    db.flush()

    for st in staff_rows:
        sal = db.scalar(
            select(SalaryStructure)
            .where(
                SalaryStructure.staff_id == st.id,
                SalaryStructure.valid_from <= m_end,
                or_(SalaryStructure.valid_to.is_(None), SalaryStructure.valid_to >= m_start),
            )
            .order_by(SalaryStructure.valid_from.desc())
            .limit(1)
        )
        base_paise = sal.base_paise if sal else 0

        atts = db.scalars(
            select(Attendance).where(
                Attendance.staff_id == st.id,
                Attendance.attendance_date >= m_start,
                Attendance.attendance_date <= m_end,
            )
        ).all()
        absent_days = sum(1 for a in atts if a.status == AttendanceStatus.ABSENT.value)
        half_days = sum(1 for a in atts if a.status == AttendanceStatus.HALF_DAY.value)
        deduct_paise = 0
        if base_paise > 0 and (absent_days > 0 or half_days > 0):
            units = absent_days * 2 + half_days
            deduct_paise = min(base_paise, (base_paise * units) // (days_in_month * 2))

        ps = Payslip(
            run_id=run.id,
            staff_id=st.id,
            base_paise=base_paise,
            net_paise=max(0, base_paise - deduct_paise),
            status=PayslipStatus.DRAFT.value,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(ps)
        db.flush()

        if deduct_paise > 0:
            db.add(
                PayslipLine(
                    payslip_id=ps.id,
                    kind=PayslipLineKind.DEDUCTION.value,
                    label=f"Attendance deduction ({absent_days} absent, {half_days} half-day)",
                    amount_paise=deduct_paise,
                    created_by_staff_id=ctx.staff_id,
                    updated_by_staff_id=ctx.staff_id,
                )
            )

    db.flush()
    out = _payroll_run_to_out(db, run, include_payslips=True)
    write_audit(
        db,
        ctx,
        action="payroll_run.create",
        entity_type="payroll_run",
        entity_id=run.id,
        after={"month": run.month, "staff_count": out.staff_count, "total_net_paise": out.total_net_paise},
    )
    db.commit()
    return out


def add_payslip_line(
    db: Session,
    ctx: CurrentUser,
    payslip_id: int,
    payload: PayslipLineCreateRequest,
) -> PayslipOut:
    ps = db.get(Payslip, payslip_id)
    if ps is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYSLIP_NOT_FOUND", "Payslip not found.")
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == ps.run_id, PayrollRun.branch_id == ctx.branch_id))
    if run is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYSLIP_NOT_FOUND", "Payslip not found.")
    if run.status != PayrollRunStatus.DRAFT.value or ps.status != PayslipStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "PAYROLL_FINALIZED", "Lines can only be added while payroll run is draft.")

    amt = resolve_paise(paise=payload.amount_paise, rupees=payload.amount_rupees, field_label="Amount", required=True)
    assert amt is not None

    existing_lines = db.scalars(select(PayslipLine).where(PayslipLine.payslip_id == ps.id)).all()
    allow_p = sum(l.amount_paise for l in existing_lines if l.kind == PayslipLineKind.ALLOWANCE.value)
    deduct_p = sum(l.amount_paise for l in existing_lines if l.kind == PayslipLineKind.DEDUCTION.value)
    if payload.kind == PayslipLineKind.ALLOWANCE:
        allow_p += amt
    else:
        deduct_p += amt

    new_net = ps.base_paise + allow_p - deduct_p
    if new_net < 0:
        raise AppError(status.HTTP_409_CONFLICT, "NEGATIVE_NET_PAY", "Deductions cannot exceed gross pay.")

    before_net = ps.net_paise
    line = PayslipLine(
        payslip_id=ps.id,
        kind=payload.kind.value,
        label=payload.label,
        amount_paise=amt,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(line)
    ps.net_paise = new_net
    ps.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="payslip_line.add",
        entity_type="payslip_line",
        entity_id=line.id,
        before={"net_paise": before_net},
        after={"kind": line.kind, "label": line.label, "amount_paise": line.amount_paise, "net_paise": new_net},
    )
    db.commit()
    return _payslips_to_out(db, [ps], {run.id: run})[0]


def finalize_payroll_run(db: Session, ctx: CurrentUser, run_id: int) -> PayrollRunOut:
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == run_id, PayrollRun.branch_id == ctx.branch_id))
    if run is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYROLL_RUN_NOT_FOUND", "Payroll run not found.")
    if run.status != PayrollRunStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_FINAL", "Payroll run is already finalized.")
    run.status = PayrollRunStatus.FINAL.value
    run.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="payroll_run.finalize",
        entity_type="payroll_run",
        entity_id=run.id,
        before={"status": PayrollRunStatus.DRAFT.value},
        after={"status": run.status},
    )
    db.commit()
    return _payroll_run_to_out(db, run, include_payslips=True)


def mark_payslip_paid(db: Session, ctx: CurrentUser, payslip_id: int) -> PayslipOut:
    ps = db.get(Payslip, payslip_id)
    if ps is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYSLIP_NOT_FOUND", "Payslip not found.")
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == ps.run_id, PayrollRun.branch_id == ctx.branch_id))
    if run is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PAYSLIP_NOT_FOUND", "Payslip not found.")
    if run.status != PayrollRunStatus.FINAL.value:
        raise AppError(status.HTTP_409_CONFLICT, "RUN_NOT_FINAL", "Finalize the payroll run before marking payslips paid.")
    if ps.status == PayslipStatus.PAID.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_PAID", "Payslip is already marked paid.")
    now = utc_now()
    ps.status = PayslipStatus.PAID.value
    ps.paid_at = now
    ps.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="payslip.mark_paid",
        entity_type="payslip",
        entity_id=ps.id,
        before={"status": PayslipStatus.DRAFT.value},
        after={"status": ps.status, "paid_at": now.isoformat()},
    )
    db.commit()
    return _payslips_to_out(db, [ps], {run.id: run})[0]


def get_my_payslips(db: Session, ctx: CurrentUser) -> list[PayslipOut]:
    rows = db.execute(
        select(Payslip, PayrollRun)
        .join(PayrollRun, PayrollRun.id == Payslip.run_id)
        .where(
            Payslip.staff_id == ctx.staff_id,
            PayrollRun.branch_id == ctx.branch_id,
            PayrollRun.status == PayrollRunStatus.FINAL.value,
        )
        .order_by(PayrollRun.month.desc(), Payslip.id.desc())
        .limit(24)
    ).all()
    if not rows:
        return []
    slips = [ps for ps, _ in rows]
    run_map = {run.id: run for _, run in rows}
    return _payslips_to_out(db, slips, run_map)
