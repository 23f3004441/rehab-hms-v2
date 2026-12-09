"""Staff working hours schedule replacement and approved leave management services."""
from __future__ import annotations

from datetime import date, time
from typing import Any

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError
from app.models.clinical import Appointment
from app.models.enums import (
    AppointmentKind,
    AppointmentStatus,
    LeaveRequestStatus,
    RefListKey,
    StaffStatus,
)
from app.models.foundation import RefItem, Staff, StaffBranch
from app.models.patients import Patient
from app.models.staff_ops import LeaveRequest, WorkingHours
from app.schemas.calendar import (
    LeaveCancelRequest,
    LeaveCreateRequest,
    LeaveCreateResponse,
    LeaveOut,
    ScheduleClashOut,
    WorkingHoursCopyRequest,
    WorkingHoursCopyResponse,
    WorkingHoursCopyTargetOut,
    WorkingHoursReplaceRequest,
    WorkingHoursReplaceResponse,
    WorkingHoursRowOut,
)
from app.services.availability import get_staff_working_windows, is_staff_schedulable, utc_to_local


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


def _date_windows_overlap(f1: date, t1: date | None, f2: date, t2: date | None) -> bool:
    return (t1 is None or f2 <= t1) and (t2 is None or f1 <= t2)


def _wh_row_out(row: WorkingHours) -> WorkingHoursRowOut:
    return WorkingHoursRowOut(
        id=row.id,
        staff_id=row.staff_id,
        branch_id=row.branch_id,
        weekday=row.weekday,
        start_time=row.start_time.strftime("%H:%M"),
        end_time=row.end_time.strftime("%H:%M"),
        break_start=row.break_start.strftime("%H:%M") if row.break_start else None,
        break_end=row.break_end.strftime("%H:%M") if row.break_end else None,
        shift_label=row.shift_label,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
    )


def _wh_snapshot(rows: list[WorkingHours]) -> list[dict[str, Any]]:
    return [
        {
            "weekday": r.weekday,
            "start_time": r.start_time.strftime("%H:%M"),
            "end_time": r.end_time.strftime("%H:%M"),
            "break_start": r.break_start.strftime("%H:%M") if r.break_start else None,
            "break_end": r.break_end.strftime("%H:%M") if r.break_end else None,
            "shift_label": r.shift_label,
            "valid_from": r.valid_from.isoformat(),
            "valid_to": r.valid_to.isoformat() if r.valid_to else None,
        }
        for r in rows
    ]


def get_staff_working_hours(db: Session, ctx: CurrentUser, staff_id: int) -> list[WorkingHoursRowOut]:
    _ensure_branch_staff(db, ctx.branch_id, staff_id)
    rows = db.scalars(
        select(WorkingHours)
        .where(WorkingHours.staff_id == staff_id, WorkingHours.branch_id == ctx.branch_id)
        .order_by(WorkingHours.weekday.asc(), WorkingHours.start_time.asc(), WorkingHours.id.asc())
    ).all()
    return [_wh_row_out(r) for r in rows]


def replace_staff_working_hours(
    db: Session,
    ctx: CurrentUser,
    staff_id: int,
    payload: WorkingHoursReplaceRequest,
) -> WorkingHoursReplaceResponse:
    _ensure_branch_staff(db, ctx.branch_id, staff_id)
    grid_minutes = int(get_setting(db, ctx.branch_id, "calendar_grid_minutes"))

    parsed_rows: list[dict[str, Any]] = []
    for idx, item in enumerate(payload.rows):
        s_t = time.fromisoformat(item.start_time)
        e_t = time.fromisoformat(item.end_time)
        s_min = s_t.hour * 60 + s_t.minute
        e_min = e_t.hour * 60 + e_t.minute
        if (s_min % grid_minutes) != 0 or (e_min % grid_minutes) != 0:
            raise FieldValidationError(
                {f"rows.{idx}": f"Shift times must align with the {grid_minutes}-minute grid."}
            )
        if (item.break_start is None) != (item.break_end is None):
            missing_key = f"rows.{idx}.break_end" if item.break_start else f"rows.{idx}.break_start"
            raise FieldValidationError(
                {missing_key: "Enter both lunch break start and end times, or leave both blank."}
            )
        br_s = time.fromisoformat(item.break_start) if item.break_start else None
        br_e = time.fromisoformat(item.break_end) if item.break_end else None
        if br_s is not None and br_e is not None:
            if br_s <= s_t:
                raise FieldValidationError(
                    {f"rows.{idx}.break_start": "Lunch break must start after the shift starts."}
                )
            if br_e <= br_s:
                raise FieldValidationError(
                    {f"rows.{idx}.break_end": "Lunch break end time must be after its start time."}
                )
            if br_e >= e_t:
                raise FieldValidationError(
                    {f"rows.{idx}.break_end": "Lunch break must end before the shift ends."}
                )
        for prev in parsed_rows:
            if prev["weekday"] == item.weekday and _date_windows_overlap(
                prev["valid_from"], prev["valid_to"], item.valid_from, item.valid_to
            ):
                if s_t < prev["end_time"] and e_t > prev["start_time"]:
                    raise FieldValidationError(
                        {f"rows.{idx}": "Overlapping working-hours shift on the same weekday and validity window."}
                    )
        parsed_rows.append(
            {
                "weekday": item.weekday,
                "start_time": s_t,
                "end_time": e_t,
                "break_start": br_s,
                "break_end": br_e,
                "shift_label": item.shift_label,
                "valid_from": item.valid_from,
                "valid_to": item.valid_to,
            }
        )

    existing_rows = db.scalars(
        select(WorkingHours)
        .where(WorkingHours.staff_id == staff_id, WorkingHours.branch_id == ctx.branch_id)
        .order_by(WorkingHours.weekday.asc(), WorkingHours.start_time.asc(), WorkingHours.id.asc())
    ).all()
    before = _wh_snapshot(list(existing_rows))

    db.execute(
        delete(WorkingHours).where(
            WorkingHours.staff_id == staff_id,
            WorkingHours.branch_id == ctx.branch_id,
        )
    )
    new_objs: list[WorkingHours] = []
    for row_data in parsed_rows:
        obj = WorkingHours(
            staff_id=staff_id,
            branch_id=ctx.branch_id,
            weekday=row_data["weekday"],
            start_time=row_data["start_time"],
            end_time=row_data["end_time"],
            break_start=row_data["break_start"],
            break_end=row_data["break_end"],
            shift_label=row_data["shift_label"],
            valid_from=row_data["valid_from"],
            valid_to=row_data["valid_to"],
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(obj)
        new_objs.append(obj)
    db.flush()

    # Check future booked appointments outside the replaced schedule
    warnings = _find_future_working_hours_clashes(db, ctx, staff_id)

    write_audit(
        db,
        ctx,
        action="working_hours.replace",
        entity_type="staff",
        entity_id=staff_id,
        before={"rows": before},
        after={"rows": _wh_snapshot(new_objs), "clashing_future_appointments": len(warnings)},
    )
    db.commit()
    ordered = sorted(new_objs, key=lambda r: (r.weekday, r.start_time, r.id))
    return WorkingHoursReplaceResponse(
        rows=[_wh_row_out(r) for r in ordered],
        warnings=warnings,
    )


def _find_future_working_hours_clashes(
    db: Session,
    ctx: CurrentUser,
    staff_id: int,
) -> list[ScheduleClashOut]:
    now = utc_now()
    future_appts = db.execute(
        select(Appointment, Patient.full_name)
        .join(Patient, Patient.id == Appointment.patient_id)
        .where(
            Appointment.staff_id == staff_id,
            Appointment.branch_id == ctx.branch_id,
            Appointment.status == AppointmentStatus.BOOKED.value,
            Appointment.starts_at > now,
        )
        .order_by(Appointment.starts_at.asc())
    ).all()

    warnings: list[ScheduleClashOut] = []
    for appt, pt_name in future_appts:
        s_local = utc_to_local(appt.starts_at, ctx.branch_timezone)
        e_local = utc_to_local(appt.ends_at, ctx.branch_timezone)
        windows = get_staff_working_windows(
            db,
            branch_id=ctx.branch_id,
            staff_id=staff_id,
            target_date=s_local.date(),
        )
        s_min = s_local.hour * 60 + s_local.minute
        e_min = e_local.hour * 60 + e_local.minute
        inside = (
            s_local.date() == e_local.date()
            and any(s_min >= (ws.hour * 60 + ws.minute) and e_min <= (we.hour * 60 + we.minute) for ws, we in windows)
        )
        if not inside:
            warnings.append(
                ScheduleClashOut(
                    appointment_id=appt.id,
                    code=appt.code,
                    patient_name=pt_name,
                    local_date=s_local.date().isoformat(),
                    local_start_time=s_local.strftime("%H:%M"),
                    local_end_time=e_local.strftime("%H:%M"),
                    kind=AppointmentKind(appt.kind),
                )
            )
    return warnings


def copy_staff_working_hours(
    db: Session,
    ctx: CurrentUser,
    payload: WorkingHoursCopyRequest,
) -> WorkingHoursCopyResponse:
    """Copy a staff member's shifts to one or more schedulable branch clinicians atomically."""
    _ensure_branch_staff(db, ctx.branch_id, payload.from_staff_id)
    src_rows = db.scalars(
        select(WorkingHours)
        .where(WorkingHours.staff_id == payload.from_staff_id, WorkingHours.branch_id == ctx.branch_id)
        .order_by(WorkingHours.weekday.asc(), WorkingHours.start_time.asc(), WorkingHours.id.asc())
    ).all()
    if not src_rows:
        raise FieldValidationError({"from_staff_id": "Source staff member has no saved shifts to copy."})

    target_summaries: list[WorkingHoursCopyTargetOut] = []
    for target_id in payload.to_staff_ids:
        target_staff = db.scalar(
            select(Staff)
            .join(StaffBranch, StaffBranch.staff_id == Staff.id)
            .where(Staff.id == target_id, StaffBranch.branch_id == ctx.branch_id)
        )
        if target_staff is None or target_staff.status != StaffStatus.ACTIVE.value:
            raise FieldValidationError({"to_staff_ids": f"Target staff #{target_id} is not active in this branch."})
        if not is_staff_schedulable(db, branch_id=ctx.branch_id, staff_id=target_id):
            raise FieldValidationError(
                {"to_staff_ids": f"{target_staff.full_name} is not schedulable (requires an active Doctor or Therapist role)."}
            )

        existing_rows = list(
            db.scalars(
                select(WorkingHours)
                .where(WorkingHours.staff_id == target_id, WorkingHours.branch_id == ctx.branch_id)
                .order_by(WorkingHours.weekday.asc(), WorkingHours.start_time.asc(), WorkingHours.id.asc())
            ).all()
        )
        before_snap = _wh_snapshot(existing_rows)

        if payload.mode == "replace":
            db.execute(
                delete(WorkingHours).where(
                    WorkingHours.staff_id == target_id,
                    WorkingHours.branch_id == ctx.branch_id,
                )
            )
            final_rows: list[WorkingHours] = []
        else:
            final_rows = list(existing_rows)
            for src in src_rows:
                for ex in existing_rows:
                    if ex.weekday == src.weekday and _date_windows_overlap(
                        ex.valid_from, ex.valid_to, src.valid_from, src.valid_to
                    ):
                        if src.start_time < ex.end_time and src.end_time > ex.start_time:
                            raise FieldValidationError(
                                {
                                    "to_staff_ids": (
                                        f"Copied shift ({src.start_time.strftime('%H:%M')}-{src.end_time.strftime('%H:%M')}) "
                                        f"overlaps an existing shift for {target_staff.full_name}."
                                    )
                                }
                            )

        for src in src_rows:
            cloned = WorkingHours(
                staff_id=target_id,
                branch_id=ctx.branch_id,
                weekday=src.weekday,
                start_time=src.start_time,
                end_time=src.end_time,
                break_start=src.break_start,
                break_end=src.break_end,
                shift_label=src.shift_label,
                valid_from=src.valid_from,
                valid_to=src.valid_to,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
            db.add(cloned)
            final_rows.append(cloned)

        db.flush()
        warnings = _find_future_working_hours_clashes(db, ctx, target_id)
        write_audit(
            db,
            ctx,
            action="working_hours.copy",
            entity_type="staff",
            entity_id=target_id,
            before={"rows": before_snap},
            after={
                "rows": _wh_snapshot(final_rows),
                "copied_from_staff_id": payload.from_staff_id,
                "mode": payload.mode,
                "clashing_future_appointments": len(warnings),
            },
            reason=f"Copied working hours from staff #{payload.from_staff_id} ({payload.mode})",
        )
        target_summaries.append(
            WorkingHoursCopyTargetOut(
                staff_id=target_id,
                staff_name=target_staff.full_name,
                copied_count=len(src_rows),
                warnings=warnings,
            )
        )

    db.commit()
    return WorkingHoursCopyResponse(
        mode=payload.mode,
        from_staff_id=payload.from_staff_id,
        targets=target_summaries,
    )


def _leave_out(lv: LeaveRequest, staff_name: str) -> LeaveOut:
    return LeaveOut(
        id=lv.id,
        staff_id=lv.staff_id,
        staff_name=staff_name,
        leave_type_value=lv.leave_type_value,
        from_date=lv.from_date,
        to_date=lv.to_date,
        status=LeaveRequestStatus(lv.status),
        reason=lv.reason,
        decided_by_staff_id=lv.decided_by_staff_id,
        decided_at=lv.decided_at,
    )


def _leave_snapshot(lv: LeaveRequest) -> dict[str, Any]:
    return {
        "id": lv.id,
        "staff_id": lv.staff_id,
        "leave_type_value": lv.leave_type_value,
        "from_date": lv.from_date.isoformat(),
        "to_date": lv.to_date.isoformat(),
        "status": lv.status,
        "reason": lv.reason,
    }


def list_leaves(
    db: Session,
    ctx: CurrentUser,
    *,
    staff_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status_filter: LeaveRequestStatus | None = None,
) -> list[LeaveOut]:
    stmt = (
        select(LeaveRequest, Staff.full_name)
        .join(Staff, Staff.id == LeaveRequest.staff_id)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(StaffBranch.branch_id == ctx.branch_id)
    )
    if staff_id is not None:
        stmt = stmt.where(LeaveRequest.staff_id == staff_id)
    if date_from is not None:
        stmt = stmt.where(LeaveRequest.to_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(LeaveRequest.from_date <= date_to)
    if status_filter is not None:
        stmt = stmt.where(LeaveRequest.status == status_filter.value)
    rows = db.execute(stmt.order_by(LeaveRequest.from_date.desc(), LeaveRequest.id.desc())).all()
    return [_leave_out(lv, st_name) for lv, st_name in rows]


def create_approved_leave(
    db: Session,
    ctx: CurrentUser,
    payload: LeaveCreateRequest,
) -> LeaveCreateResponse:
    staff = _ensure_branch_staff(db, ctx.branch_id, payload.staff_id)
    if staff.status != StaffStatus.ACTIVE.value:
        raise FieldValidationError({"staff_id": "Leave can only be recorded for active staff."})

    leave_ref = db.scalar(
        select(RefItem).where(
            RefItem.list_key == RefListKey.LEAVE_TYPE.value,
            func.lower(RefItem.value) == payload.leave_type_value.strip().lower(),
            RefItem.is_active.is_(True),
        )
    )
    if leave_ref is None:
        raise FieldValidationError({"leave_type_value": "Invalid or inactive leave type."})

    now = utc_now()
    lv = LeaveRequest(
        staff_id=staff.id,
        leave_type_value=leave_ref.value,
        from_date=payload.from_date,
        to_date=payload.to_date,
        status=LeaveRequestStatus.APPROVED.value,
        decided_by_staff_id=ctx.staff_id,
        decided_at=now,
        reason=payload.reason,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(lv)
    db.flush()

    # Report clashing booked appointments without cancelling them
    booked_rows = db.execute(
        select(Appointment, Patient.full_name)
        .join(Patient, Patient.id == Appointment.patient_id)
        .where(
            Appointment.staff_id == staff.id,
            Appointment.branch_id == ctx.branch_id,
            Appointment.status == AppointmentStatus.BOOKED.value,
        )
        .order_by(Appointment.starts_at.asc())
    ).all()
    clashes: list[ScheduleClashOut] = []
    for appt, pt_name in booked_rows:
        s_local = utc_to_local(appt.starts_at, ctx.branch_timezone)
        e_local = utc_to_local(appt.ends_at, ctx.branch_timezone)
        if payload.from_date <= s_local.date() <= payload.to_date:
            clashes.append(
                ScheduleClashOut(
                    appointment_id=appt.id,
                    code=appt.code,
                    patient_name=pt_name,
                    local_date=s_local.date().isoformat(),
                    local_start_time=s_local.strftime("%H:%M"),
                    local_end_time=e_local.strftime("%H:%M"),
                    kind=AppointmentKind(appt.kind),
                )
            )

    write_audit(
        db,
        ctx,
        action="leave.create",
        entity_type="leave_request",
        entity_id=lv.id,
        before=None,
        after={**_leave_snapshot(lv), "clashing_appointments": len(clashes)},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(lv)
    return LeaveCreateResponse(
        leave=_leave_out(lv, staff.full_name),
        clashing_appointments=clashes,
    )


def cancel_leave(
    db: Session,
    ctx: CurrentUser,
    leave_id: int,
    payload: LeaveCancelRequest,
) -> LeaveOut:
    lv = db.get(LeaveRequest, leave_id)
    if lv is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_NOT_FOUND", "Leave entry not found.")
    staff = _ensure_branch_staff(db, ctx.branch_id, lv.staff_id)
    if lv.status != LeaveRequestStatus.APPROVED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only approved leave can be cancelled.")

    before = _leave_snapshot(lv)
    lv.status = LeaveRequestStatus.CANCELLED.value
    lv.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="leave.cancel",
        entity_type="leave_request",
        entity_id=lv.id,
        before=before,
        after=_leave_snapshot(lv),
        reason=payload.reason,
    )
    db.commit()
    db.refresh(lv)
    return _leave_out(lv, staff.full_name)
