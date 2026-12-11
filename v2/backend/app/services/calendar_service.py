"""Appointment booking, reschedule, cancel, no-show, week view, and today queue services."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError
from app.db.codes import CODE_PREFIXES, next_code
from app.models.care_plan import Followup
from app.models.clinical import Appointment, Episode
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    FollowupStatus,
    LeaveRequestStatus,
    PatientStatus,
)
from app.models.foundation import Holiday, Staff
from app.models.patients import Patient
from app.models.staff_ops import LeaveRequest, WorkingHours
from app.schemas.calendar import (
    AppointmentBookRequest,
    AppointmentCancelRequest,
    AppointmentNoShowRequest,
    AppointmentOut,
    AppointmentRescheduleRequest,
    BookableStaffOut,
    DayResponseOut,
    DayWorkingBlockOut,
    TodayQueueOut,
    WeekHolidayOut,
    WeekLeaveBlockOut,
    WeekResponseOut,
    WeekWorkingBlockOut,
)
from app.services.availability import (
    ACTIVE_SLOT_STATUSES,
    BOOKABLE_KINDS_C1,
    branch_now_local,
    branch_today_local,
    branch_tz,
    get_staff_working_windows,
    is_staff_bookable,
    list_bookable_staff,
    slot_minutes_for_kind,
    utc_to_local,
)
from app.services import billing_interface
from app.services.patient_service import calculate_age, mask_phone


def acquire_staff_lock(db: Session, staff_id: int) -> Staff | None:
    """Acquire an exclusive booking lock on the target staff row (BEGIN IMMEDIATE on SQLite, FOR UPDATE on Postgres)."""
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        if not db.new and not db.dirty and not db.deleted:
            if db.in_transaction():
                db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
        return db.get(Staff, staff_id)
    return db.scalar(select(Staff).where(Staff.id == staff_id).with_for_update())


def appointment_snapshot(appt: Appointment) -> dict[str, Any]:
    return {
        "id": appt.id,
        "code": appt.code,
        "branch_id": appt.branch_id,
        "patient_id": appt.patient_id,
        "episode_id": appt.episode_id,
        "followup_id": appt.followup_id,
        "kind": appt.kind,
        "staff_id": appt.staff_id,
        "starts_at": ensure_utc(appt.starts_at).isoformat(),
        "ends_at": ensure_utc(appt.ends_at).isoformat(),
        "location": appt.location,
        "status": appt.status,
        "cancel_reason": appt.cancel_reason,
        "checked_in_at": ensure_utc(appt.checked_in_at).isoformat() if appt.checked_in_at else None,
        "checked_in_by_staff_id": appt.checked_in_by_staff_id,
    }


def count_patient_noshows_12m(db: Session, patient_id: int) -> int:
    cutoff = utc_now() - timedelta(days=365)
    return int(
        db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.patient_id == patient_id,
                Appointment.status == AppointmentStatus.NO_SHOW.value,
                Appointment.starts_at >= cutoff,
            )
        )
        or 0
    )


def can_see_patient_in_calendar(db: Session, ctx: CurrentUser, appt: Appointment) -> bool:
    if ctx.is_admin or ctx.has_scope("patients.see_all"):
        return True
    if appt.staff_id == ctx.staff_id:
        return True
    visible_id = db.scalar(
        select(Patient.id).where(Patient.id == appt.patient_id, visible_patient_filter(ctx))
    )
    return visible_id is not None


def appointment_to_out(
    db: Session,
    ctx: CurrentUser,
    appt: Appointment,
    *,
    patient: Patient | None = None,
    staff: Staff | None = None,
    force_visible: bool = False,
) -> AppointmentOut:
    pt = patient or db.get(Patient, appt.patient_id)
    st = staff or db.get(Staff, appt.staff_id)
    local_now = branch_now_local(ctx.branch_timezone)
    local_today = local_now.date()
    s_local = utc_to_local(appt.starts_at, ctx.branch_timezone)
    e_local = utc_to_local(appt.ends_at, ctx.branch_timezone)
    not_arrived_yet = (
        appt.status == AppointmentStatus.BOOKED.value
        and s_local.date() == local_today
        and s_local < local_now
    )

    visible = force_visible or can_see_patient_in_calendar(db, ctx, appt)
    limit = int(get_setting(db, ctx.branch_id, "noshow_limit"))
    if not visible or pt is None:
        return AppointmentOut(
            id=appt.id,
            code=appt.code,
            branch_id=appt.branch_id,
            staff_id=appt.staff_id,
            staff_name=st.full_name if st else f"Staff #{appt.staff_id}",
            patient_id=None,
            patient_code=None,
            patient_name="Busy",
            patient_age=None,
            patient_sex=None,
            patient_masked_phone=None,
            is_busy=True,
            episode_id=None,
            followup_id=None,
            kind=AppointmentKind(appt.kind),
            location=AppointmentLocation(appt.location),
            status=AppointmentStatus(appt.status),
            starts_at=ensure_utc(appt.starts_at),
            ends_at=ensure_utc(appt.ends_at),
            local_date=s_local.date().isoformat(),
            local_start_time=s_local.strftime("%H:%M"),
            local_end_time=e_local.strftime("%H:%M"),
            cancel_reason=None,
            checked_in_at=ensure_utc(appt.checked_in_at) if appt.checked_in_at else None,
            checked_in_by_staff_id=appt.checked_in_by_staff_id,
            not_arrived_yet=not_arrived_yet,
            missed_appointments_count=0,
            noshow_limit=limit,
            missed_warning=None,
        )

    noshow_count = count_patient_noshows_12m(db, pt.id)
    missed_warning = (
        f"Patient has {noshow_count} missed appointments in the last 12 months (alert threshold {limit})."
        if noshow_count >= limit
        else None
    )
    return AppointmentOut(
        id=appt.id,
        code=appt.code,
        branch_id=appt.branch_id,
        staff_id=appt.staff_id,
        staff_name=st.full_name if st else f"Staff #{appt.staff_id}",
        patient_id=pt.id,
        patient_code=pt.code,
        patient_name=pt.full_name,
        patient_age=calculate_age(pt.date_of_birth, local_today),
        patient_sex=pt.sex,
        patient_masked_phone=mask_phone(pt.phone),
        is_busy=False,
        episode_id=appt.episode_id,
        followup_id=appt.followup_id,
        kind=AppointmentKind(appt.kind),
        location=AppointmentLocation(appt.location),
        status=AppointmentStatus(appt.status),
        starts_at=ensure_utc(appt.starts_at),
        ends_at=ensure_utc(appt.ends_at),
        local_date=s_local.date().isoformat(),
        local_start_time=s_local.strftime("%H:%M"),
        local_end_time=e_local.strftime("%H:%M"),
        cancel_reason=appt.cancel_reason,
        checked_in_at=ensure_utc(appt.checked_in_at) if appt.checked_in_at else None,
        checked_in_by_staff_id=appt.checked_in_by_staff_id,
        not_arrived_yet=not_arrived_yet,
        missed_appointments_count=noshow_count,
        noshow_limit=limit,
        missed_warning=missed_warning,
    )


def validate_slot_and_overlaps(
    db: Session,
    *,
    branch_id: int,
    branch_timezone: str,
    staff_id: int,
    patient_id: int,
    kind: str,
    target_date: date,
    start_time_str: str,
    exclude_appt_id: int | None = None,
) -> tuple[datetime, datetime]:
    """Enforce date/time/horizon/holiday/leave/working-hours/overlap rules inside a transaction."""
    tz = branch_tz(branch_timezone)
    local_now = utc_now().astimezone(tz)
    local_today = local_now.date()
    horizon = int(get_setting(db, branch_id, "booking_horizon_days"))
    max_date = local_today + timedelta(days=horizon)

    if target_date < local_today:
        raise FieldValidationError({"date": "Cannot book an appointment in the past."})
    if target_date > max_date:
        raise FieldValidationError({"date": f"Booking date cannot be more than {horizon} days ahead ({max_date.isoformat()})."})

    if not is_staff_bookable(db, branch_id=branch_id, staff_id=staff_id, kind=kind):
        raise FieldValidationError({"staff_id": "This person cannot be booked for this kind of appointment."})

    t_start = time.fromisoformat(start_time_str)
    grid_minutes = int(get_setting(db, branch_id, "calendar_grid_minutes"))
    start_min = t_start.hour * 60 + t_start.minute
    if start_min % grid_minutes != 0:
        raise FieldValidationError({"start_time": f"Start time must align with the {grid_minutes}-minute grid."})

    duration = slot_minutes_for_kind(db, branch_id, kind)
    end_min = start_min + duration
    if end_min > 24 * 60:
        raise FieldValidationError({"start_time": "Appointment extends past midnight."})

    holiday = db.scalar(
        select(Holiday).where(Holiday.branch_id == branch_id, Holiday.holiday_date == target_date)
    )
    if holiday is not None:
        raise FieldValidationError({"date": f"Centre is closed on holiday ({holiday.name})."})

    leave = db.scalar(
        select(LeaveRequest).where(
            LeaveRequest.staff_id == staff_id,
            LeaveRequest.status == LeaveRequestStatus.APPROVED.value,
            LeaveRequest.from_date <= target_date,
            LeaveRequest.to_date >= target_date,
        )
    )
    if leave is not None:
        raise FieldValidationError({"staff_id": "Staff member is on approved leave on this date."})

    windows = get_staff_working_windows(db, branch_id=branch_id, staff_id=staff_id, target_date=target_date)
    fits_window = any(
        start_min >= (ws.hour * 60 + ws.minute) and end_min <= (we.hour * 60 + we.minute)
        for ws, we in windows
    )
    if not fits_window:
        raise FieldValidationError({"start_time": "Selected time is outside staff working hours or centre operating hours."})

    s_local = datetime.combine(target_date, t_start, tzinfo=tz)
    if target_date == local_today and s_local <= local_now:
        raise FieldValidationError({"start_time": "Cannot book a start time that has already passed today."})

    s_utc = s_local.astimezone(timezone.utc)
    e_utc = s_utc + timedelta(minutes=duration)

    staff_conflict_stmt = select(Appointment).where(
        Appointment.staff_id == staff_id,
        Appointment.status.in_(ACTIVE_SLOT_STATUSES),
        Appointment.starts_at < e_utc,
        Appointment.ends_at > s_utc,
    )
    if exclude_appt_id is not None:
        staff_conflict_stmt = staff_conflict_stmt.where(Appointment.id != exclude_appt_id)
    if db.scalar(staff_conflict_stmt.limit(1)) is not None:
        raise AppError(status.HTTP_409_CONFLICT, "SLOT_TAKEN", "This slot is already taken for the selected staff member.")

    pt_conflict_stmt = select(Appointment).where(
        Appointment.patient_id == patient_id,
        Appointment.status.in_(ACTIVE_SLOT_STATUSES),
        Appointment.starts_at < e_utc,
        Appointment.ends_at > s_utc,
    )
    if exclude_appt_id is not None:
        pt_conflict_stmt = pt_conflict_stmt.where(Appointment.id != exclude_appt_id)
    if db.scalar(pt_conflict_stmt.limit(1)) is not None:
        raise AppError(status.HTTP_409_CONFLICT, "PATIENT_OVERLAP", "Patient already has another active appointment overlapping this time.")

    return s_utc, e_utc


def book_appointment(
    db: Session,
    ctx: CurrentUser,
    payload: AppointmentBookRequest,
) -> AppointmentOut:
    if payload.kind not in BOOKABLE_KINDS_C1:
        raise FieldValidationError({"kind": "Only assessment, reconsultation, or follow_up appointments can be booked here."})

    staff = acquire_staff_lock(db, payload.staff_id)
    if staff is None:
        raise FieldValidationError({"staff_id": "Staff member not found."})

    patient = db.get(Patient, payload.patient_id)
    if patient is None or patient.home_branch_id != ctx.branch_id:
        raise FieldValidationError({"patient_id": "Patient not found in this branch."})
    if patient.status != PatientStatus.ACTIVE.value:
        raise FieldValidationError({"patient_id": "Only active patients can be booked."})
    if get_setting(db, ctx.branch_id, "registration_fee_blocks_booking") and (
        billing_interface.get_registration_fee_status(db, patient.id) == "due"
    ):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REGISTRATION_FEE_DUE",
            "The registration fee is due. Collect or waive it before booking.",
        )

    # Active assessment / reconsultation rule
    if payload.kind in (AppointmentKind.ASSESSMENT.value, AppointmentKind.RECONSULTATION.value):
        existing_active = db.scalar(
            select(Appointment).where(
                Appointment.patient_id == patient.id,
                Appointment.kind.in_((AppointmentKind.ASSESSMENT.value, AppointmentKind.RECONSULTATION.value)),
                Appointment.status.in_((AppointmentStatus.BOOKED.value, AppointmentStatus.ARRIVED.value)),
            ).limit(1)
        )
        if existing_active is not None:
            existing_out = appointment_to_out(db, ctx, existing_active, patient=patient, force_visible=True)
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ALREADY_BOOKED",
                "Patient already has an active assessment or reconsultation appointment.",
                extra={"appointment": existing_out.model_dump(mode="json")},
            )

    if payload.kind == AppointmentKind.RECONSULTATION.value:
        has_ep = db.scalar(select(Episode.id).where(Episode.patient_id == patient.id).limit(1))
        if has_ep is None:
            raise FieldValidationError({"kind": "Reconsultation requires at least one earlier episode for this patient."})

    followup: Followup | None = None
    episode_id: int | None = None
    if payload.kind == AppointmentKind.FOLLOW_UP.value:
        if payload.followup_id is None:
            raise FieldValidationError({"followup_id": "A follow-up item is required when booking a follow-up visit."})
        followup = db.get(Followup, payload.followup_id)
        if followup is None:
            raise FieldValidationError({"followup_id": "Follow-up item not found."})
        fu_ep = db.get(Episode, followup.episode_id)
        if fu_ep is None or fu_ep.patient_id != patient.id:
            raise FieldValidationError({"followup_id": "Follow-up item does not belong to this patient."})
        if followup.status not in (FollowupStatus.DUE.value, FollowupStatus.RESCHEDULED.value):
            raise FieldValidationError({"followup_id": "Only due or rescheduled follow-ups can be booked."})
        if followup.appointment_id is not None:
            raise AppError(status.HTTP_409_CONFLICT, "ALREADY_BOOKED", "This follow-up already has an appointment linked.")
        episode_id = fu_ep.id
    elif payload.followup_id is not None:
        raise FieldValidationError({"followup_id": "followup_id is only allowed for kind follow_up."})

    s_utc, e_utc = validate_slot_and_overlaps(
        db,
        branch_id=ctx.branch_id,
        branch_timezone=ctx.branch_timezone,
        staff_id=staff.id,
        patient_id=patient.id,
        kind=payload.kind,
        target_date=payload.date,
        start_time_str=payload.start_time,
    )

    appt = Appointment(
        code=next_code(db, CODE_PREFIXES["appointment"]),
        branch_id=ctx.branch_id,
        patient_id=patient.id,
        episode_id=episode_id,
        kind=payload.kind,
        staff_id=staff.id,
        starts_at=s_utc,
        ends_at=e_utc,
        location=payload.location.value,
        status=AppointmentStatus.BOOKED.value,
        followup_id=followup.id if followup else None,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(appt)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "SLOT_TAKEN", "This slot was just taken by another user.") from exc

    if followup is not None:
        followup.appointment_id = appt.id
        followup.status = FollowupStatus.DUE.value
        followup.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="appointment.book",
        entity_type="appointment",
        entity_id=appt.id,
        before=None,
        after=appointment_snapshot(appt),
        patient_id=patient.id,
        episode_id=appt.episode_id,
    )
    db.commit()
    db.refresh(appt)
    return appointment_to_out(db, ctx, appt, patient=patient, staff=staff, force_visible=True)


def get_appointment_detail(db: Session, ctx: CurrentUser, appointment_id: int) -> AppointmentOut:
    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    return appointment_to_out(db, ctx, appt)


def reschedule_appointment(
    db: Session,
    ctx: CurrentUser,
    appointment_id: int,
    payload: AppointmentRescheduleRequest,
) -> AppointmentOut:
    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    if appt.status == AppointmentStatus.ARRIVED.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_ARRIVED", "Arrived appointments cannot be rescheduled.")
    if appt.status != AppointmentStatus.BOOKED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only booked appointments can be rescheduled.")

    target_staff_id = payload.staff_id if payload.staff_id is not None else appt.staff_id
    acquire_staff_lock(db, target_staff_id)
    # Re-fetch after potential lock start on SQLite
    appt = db.get(Appointment, appointment_id)
    assert appt is not None
    if appt.status != AppointmentStatus.BOOKED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only booked appointments can be rescheduled.")

    staff = db.get(Staff, target_staff_id)
    if staff is None:
        raise FieldValidationError({"staff_id": "Staff member not found."})

    before = appointment_snapshot(appt)
    s_utc, e_utc = validate_slot_and_overlaps(
        db,
        branch_id=ctx.branch_id,
        branch_timezone=ctx.branch_timezone,
        staff_id=target_staff_id,
        patient_id=appt.patient_id,
        kind=appt.kind,
        target_date=payload.date,
        start_time_str=payload.start_time,
        exclude_appt_id=appt.id,
    )

    appt.staff_id = target_staff_id
    appt.starts_at = s_utc
    appt.ends_at = e_utc
    appt.reschedule_count = (appt.reschedule_count or 0) + 1
    appt.updated_by_staff_id = ctx.staff_id

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "SLOT_TAKEN", "This slot was just taken by another user.") from exc

    write_audit(
        db,
        ctx,
        action="appointment.reschedule",
        entity_type="appointment",
        entity_id=appt.id,
        before=before,
        after=appointment_snapshot(appt),
        patient_id=appt.patient_id,
        episode_id=appt.episode_id,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(appt)
    return appointment_to_out(db, ctx, appt, staff=staff, force_visible=True)


def cancel_appointment(
    db: Session,
    ctx: CurrentUser,
    appointment_id: int,
    payload: AppointmentCancelRequest,
) -> AppointmentOut:
    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    if appt.status == AppointmentStatus.ARRIVED.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_ARRIVED", "Arrived appointments cannot be cancelled.")
    if appt.status != AppointmentStatus.BOOKED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only booked appointments can be cancelled.")

    before = appointment_snapshot(appt)
    appt.status = AppointmentStatus.CANCELLED.value
    appt.cancel_reason = payload.reason
    appt.updated_by_staff_id = ctx.staff_id

    if appt.followup_id is not None:
        followup = db.get(Followup, appt.followup_id)
        if followup is not None:
            followup.appointment_id = None
            followup.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="appointment.cancel",
        entity_type="appointment",
        entity_id=appt.id,
        before=before,
        after=appointment_snapshot(appt),
        patient_id=appt.patient_id,
        episode_id=appt.episode_id,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(appt)
    return appointment_to_out(db, ctx, appt, force_visible=True)


def mark_appointment_noshow(
    db: Session,
    ctx: CurrentUser,
    appointment_id: int,
    payload: AppointmentNoShowRequest,
) -> AppointmentOut:
    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    if appt.status != AppointmentStatus.BOOKED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only booked appointments can be marked no-show.")

    now = utc_now()
    if ensure_utc(appt.starts_at) >= now:
        raise AppError(status.HTTP_409_CONFLICT, "TOO_EARLY_FOR_NOSHOW", "Cannot mark no-show before the appointment start time has passed.")

    before = appointment_snapshot(appt)
    appt.status = AppointmentStatus.NO_SHOW.value
    appt.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="appointment.no_show",
        entity_type="appointment",
        entity_id=appt.id,
        before=before,
        after=appointment_snapshot(appt),
        patient_id=appt.patient_id,
        episode_id=appt.episode_id,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(appt)
    return appointment_to_out(db, ctx, appt, force_visible=True)


def complete_appointment(db: Session, ctx: CurrentUser, appointment_id: int) -> AppointmentOut:
    """Mark an arrived or in-progress appointment completed. A covering package session is consumed in the same transaction."""
    from app.services import package_service

    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    if appt.status not in (AppointmentStatus.ARRIVED.value, AppointmentStatus.IN_PROGRESS.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only arrived or in-progress appointments can be completed.")
    before = appointment_snapshot(appt)
    appt.status = AppointmentStatus.COMPLETED.value
    appt.ended_at = utc_now()
    appt.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db, ctx, action="appointment.complete", entity_type="appointment", entity_id=appt.id, before=before,
        after=appointment_snapshot(appt), patient_id=appt.patient_id, episode_id=appt.episode_id,
    )
    package_service.consume_for_appointment(db, ctx, appt.id)
    db.commit()
    db.refresh(appt)
    return appointment_to_out(db, ctx, appt, force_visible=True)


def get_week_schedule(
    db: Session,
    ctx: CurrentUser,
    *,
    week_start: date,
    staff_id: int | None = None,
) -> WeekResponseOut:
    if week_start.weekday() != 0:
        raise FieldValidationError({"start": "Week start date must be a Monday."})
    week_end = week_start + timedelta(days=6)
    tz = branch_tz(ctx.branch_timezone)
    local_now = utc_now().astimezone(tz)
    local_today = local_now.date()

    grid_minutes = int(get_setting(db, ctx.branch_id, "calendar_grid_minutes"))
    centre_hours = get_setting(db, ctx.branch_id, "centre_hours")

    bookable_assess = list_bookable_staff(db, branch_id=ctx.branch_id, kind=AppointmentKind.ASSESSMENT.value)
    staff_by_id: dict[int, dict[str, Any]] = {s["id"]: s for s in bookable_assess}
    if staff_id is not None:
        if staff_id not in staff_by_id:
            st = db.get(Staff, staff_id)
            if st is None:
                raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found.")
            staff_by_id = {st.id: {"id": st.id, "code": st.code, "full_name": st.full_name, "designation": st.designation, "roles": []}}
        else:
            staff_by_id = {staff_id: staff_by_id[staff_id]}

    staff_out = [
        BookableStaffOut(**staff_by_id[sid])
        for sid in sorted(staff_by_id, key=lambda i: (staff_by_id[i]["full_name"], i))
    ]
    staff_ids = [s.id for s in staff_out]

    holidays = [
        WeekHolidayOut(id=h.id, holiday_date=h.holiday_date, name=h.name)
        for h in db.scalars(
            select(Holiday)
            .where(
                Holiday.branch_id == ctx.branch_id,
                Holiday.holiday_date >= week_start,
                Holiday.holiday_date <= week_end,
            )
            .order_by(Holiday.holiday_date.asc())
        ).all()
    ]

    leave_blocks: list[WeekLeaveBlockOut] = []
    if staff_ids:
        lrows = db.execute(
            select(LeaveRequest, Staff.full_name)
            .join(Staff, Staff.id == LeaveRequest.staff_id)
            .where(
                LeaveRequest.staff_id.in_(staff_ids),
                LeaveRequest.status == LeaveRequestStatus.APPROVED.value,
                LeaveRequest.from_date <= week_end,
                LeaveRequest.to_date >= week_start,
            )
            .order_by(LeaveRequest.from_date.asc(), LeaveRequest.id.asc())
        ).all()
        leave_blocks = [
            WeekLeaveBlockOut(
                id=lv.id,
                staff_id=lv.staff_id,
                staff_name=st_name,
                leave_type_value=lv.leave_type_value,
                from_date=lv.from_date,
                to_date=lv.to_date,
                status=LeaveRequestStatus(lv.status),
            )
            for lv, st_name in lrows
        ]

    working_blocks: list[WeekWorkingBlockOut] = []
    if staff_ids:
        wh_rows = db.scalars(
            select(WorkingHours)
            .where(
                WorkingHours.branch_id == ctx.branch_id,
                WorkingHours.staff_id.in_(staff_ids),
                WorkingHours.valid_from <= week_end,
                or_(WorkingHours.valid_to.is_(None), WorkingHours.valid_to >= week_start),
            )
            .order_by(WorkingHours.staff_id.asc(), WorkingHours.weekday.asc(), WorkingHours.start_time.asc())
        ).all()
        for wh in wh_rows:
            day_date = week_start + timedelta(days=wh.weekday)
            if wh.valid_from <= day_date and (wh.valid_to is None or wh.valid_to >= day_date):
                working_blocks.append(
                    WeekWorkingBlockOut(
                        staff_id=wh.staff_id,
                        weekday=wh.weekday,
                        start_time=wh.start_time.strftime("%H:%M"),
                        end_time=wh.end_time.strftime("%H:%M"),
                        break_start=wh.break_start.strftime("%H:%M") if wh.break_start else None,
                        break_end=wh.break_end.strftime("%H:%M") if wh.break_end else None,
                        shift_label=wh.shift_label,
                    )
                )

    week_start_utc = datetime.combine(week_start, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    week_end_utc = datetime.combine(week_end + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    appt_stmt = (
        select(Appointment)
        .where(
            Appointment.branch_id == ctx.branch_id,
            Appointment.starts_at >= week_start_utc,
            Appointment.starts_at < week_end_utc,
        )
        .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
    )
    if staff_id is not None:
        appt_stmt = appt_stmt.where(Appointment.staff_id == staff_id)
    appts = db.scalars(appt_stmt).all()
    appt_outs = [appointment_to_out(db, ctx, a) for a in appts]

    return WeekResponseOut(
        week_start=week_start,
        week_end=week_end,
        branch_today=local_today,
        branch_time=local_now.strftime("%H:%M"),
        grid_minutes=grid_minutes,
        centre_hours=centre_hours,
        staff=staff_out,
        holidays=holidays,
        leave_blocks=leave_blocks,
        working_hours_blocks=working_blocks,
        appointments=appt_outs,
    )


def get_day_schedule(
    db: Session,
    ctx: CurrentUser,
    *,
    target_date: date,
    staff_id: int | None = None,
) -> DayResponseOut:
    """Return Day view data: doctors with shifts valid on `target_date`, breaks, leaves, and privacy-masked appointments."""
    from app.services.availability import WEEKDAY_NAMES

    tz = branch_tz(ctx.branch_timezone)
    local_now = utc_now().astimezone(tz)
    local_today = local_now.date()

    grid_minutes = int(get_setting(db, ctx.branch_id, "calendar_grid_minutes"))
    centre_hours_all = get_setting(db, ctx.branch_id, "centre_hours")
    centre_day = centre_hours_all.get(WEEKDAY_NAMES[target_date.weekday()]) or {"open": None, "close": None}

    bookable_assess = list_bookable_staff(db, branch_id=ctx.branch_id, kind=AppointmentKind.ASSESSMENT.value)
    staff_by_id: dict[int, dict[str, Any]] = {s["id"]: s for s in bookable_assess}
    if staff_id is not None:
        if staff_id not in staff_by_id:
            st = db.get(Staff, staff_id)
            if st is None:
                raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found.")
            staff_by_id = {st.id: {"id": st.id, "code": st.code, "full_name": st.full_name, "designation": st.designation, "roles": []}}
        else:
            staff_by_id = {staff_id: staff_by_id[staff_id]}

    candidate_ids = list(staff_by_id.keys())
    wh_rows = []
    if candidate_ids:
        wh_rows = db.scalars(
            select(WorkingHours)
            .where(
                WorkingHours.branch_id == ctx.branch_id,
                WorkingHours.staff_id.in_(candidate_ids),
                WorkingHours.weekday == target_date.weekday(),
                WorkingHours.valid_from <= target_date,
                or_(WorkingHours.valid_to.is_(None), WorkingHours.valid_to >= target_date),
            )
            .order_by(WorkingHours.staff_id.asc(), WorkingHours.start_time.asc(), WorkingHours.id.asc())
        ).all()

    staff_ids_with_shifts = {wh.staff_id for wh in wh_rows}
    staff_out = [
        BookableStaffOut(**staff_by_id[sid])
        for sid in sorted(staff_ids_with_shifts, key=lambda i: (staff_by_id[i]["full_name"], i))
    ]
    visible_staff_ids = [s.id for s in staff_out]

    working_blocks = [
        DayWorkingBlockOut(
            staff_id=wh.staff_id,
            start_time=wh.start_time.strftime("%H:%M"),
            end_time=wh.end_time.strftime("%H:%M"),
            break_start=wh.break_start.strftime("%H:%M") if wh.break_start else None,
            break_end=wh.break_end.strftime("%H:%M") if wh.break_end else None,
            shift_label=wh.shift_label,
        )
        for wh in wh_rows
    ]

    holiday = db.scalar(
        select(Holiday).where(
            Holiday.branch_id == ctx.branch_id,
            Holiday.holiday_date == target_date,
        )
    )

    leave_blocks: list[WeekLeaveBlockOut] = []
    if visible_staff_ids:
        lrows = db.execute(
            select(LeaveRequest, Staff.full_name)
            .join(Staff, Staff.id == LeaveRequest.staff_id)
            .where(
                LeaveRequest.staff_id.in_(visible_staff_ids),
                LeaveRequest.status == LeaveRequestStatus.APPROVED.value,
                LeaveRequest.from_date <= target_date,
                LeaveRequest.to_date >= target_date,
            )
            .order_by(LeaveRequest.id.asc())
        ).all()
        leave_blocks = [
            WeekLeaveBlockOut(
                id=lv.id,
                staff_id=lv.staff_id,
                staff_name=st_name,
                leave_type_value=lv.leave_type_value,
                from_date=lv.from_date,
                to_date=lv.to_date,
                status=LeaveRequestStatus(lv.status),
            )
            for lv, st_name in lrows
        ]

    day_start_utc = datetime.combine(target_date, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(target_date + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    appt_outs: list[AppointmentOut] = []
    if visible_staff_ids:
        appts = db.scalars(
            select(Appointment)
            .where(
                Appointment.branch_id == ctx.branch_id,
                Appointment.staff_id.in_(visible_staff_ids),
                Appointment.starts_at >= day_start_utc,
                Appointment.starts_at < day_end_utc,
            )
            .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
        ).all()
        appt_outs = [appointment_to_out(db, ctx, a) for a in appts]

    return DayResponseOut(
        date=target_date,
        branch_today=local_today,
        branch_time=local_now.strftime("%H:%M"),
        grid_minutes=grid_minutes,
        centre_hours=centre_day,
        is_holiday=holiday is not None,
        holiday_name=holiday.name if holiday is not None else None,
        staff=staff_out,
        leave_blocks=leave_blocks,
        working_hours_blocks=working_blocks,
        appointments=appt_outs,
    )


def get_today_queue(
    db: Session,
    ctx: CurrentUser,
    *,
    staff_id: int | None = None,
) -> TodayQueueOut:
    tz = branch_tz(ctx.branch_timezone)
    local_now = utc_now().astimezone(tz)
    local_today = local_now.date()
    day_start_utc = datetime.combine(local_today, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = (datetime.combine(local_today, time(0, 0), tzinfo=tz) + timedelta(days=1)).astimezone(timezone.utc)

    stmt = (
        select(Appointment)
        .where(
            Appointment.branch_id == ctx.branch_id,
            Appointment.starts_at >= day_start_utc,
            Appointment.starts_at < day_end_utc,
        )
        .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
    )
    if staff_id is not None:
        stmt = stmt.where(Appointment.staff_id == staff_id)

    rows = db.scalars(stmt).all()
    booked: list[AppointmentOut] = []
    arrived: list[AppointmentOut] = []
    no_show: list[AppointmentOut] = []
    cancelled: list[AppointmentOut] = []

    for a in rows:
        if not can_see_patient_in_calendar(db, ctx, a):
            continue
        out = appointment_to_out(db, ctx, a, force_visible=True)
        if a.status == AppointmentStatus.BOOKED.value:
            booked.append(out)
        elif a.status == AppointmentStatus.ARRIVED.value:
            arrived.append(out)
        elif a.status == AppointmentStatus.NO_SHOW.value:
            no_show.append(out)
        elif a.status == AppointmentStatus.CANCELLED.value:
            cancelled.append(out)

    return TodayQueueOut(
        local_date=local_today.isoformat(),
        local_time=local_now.strftime("%H:%M"),
        booked=booked,
        arrived=arrived,
        no_show=no_show,
        cancelled=cancelled,
    )
