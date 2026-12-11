"""Calendar, availability, booking, lifecycle, check-in, and episode endpoints."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID, FieldValidationError
from app.db.deps import get_db
from app.models.enums import AppointmentKind, EpisodeClinicianRole
from app.models.foundation import Staff
from app.schemas.calendar import (
    AppointmentBookRequest,
    AppointmentCancelRequest,
    AppointmentCheckInRequest,
    AppointmentNoShowRequest,
    AppointmentOut,
    AppointmentRescheduleRequest,
    AvailabilityDayOut,
    AvailabilityResponse,
    BookableStaffOut,
    CheckInResponseOut,
    DayResponseOut,
    EpisodeOut,
    ReassignClinicianRequest,
    ReassignClinicianResponseOut,
    ReassignPreviewOut,
    SlotOut,
    TodayQueueOut,
    WeekResponseOut,
)
from app.services.availability import (
    branch_today_local,
    get_free_slots,
    list_bookable_staff,
    next_available,
)
from app.services.calendar_service import (
    book_appointment,
    cancel_appointment,
    get_appointment_detail,
    get_day_schedule,
    get_today_queue,
    get_week_schedule,
    complete_appointment,
    mark_appointment_noshow,
    reschedule_appointment,
)
from app.services.episode_service import (
    check_in_appointment,
    get_reassign_preview,
    list_patient_episodes,
    reassign_episode_clinician,
)

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]

router = APIRouter(dependencies=[Depends(enforce_csrf)])


@router.get("/api/calendar/bookable-staff", response_model=list[BookableStaffOut])
def api_bookable_staff(
    kind: AppointmentKind = Query(...),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> list[BookableStaffOut]:
    rows = list_bookable_staff(db, branch_id=ctx.branch_id, kind=kind.value)
    return [BookableStaffOut(**r) for r in rows]


@router.get("/api/calendar/availability", response_model=AvailabilityResponse)
def api_availability(
    staff_id: int = Query(..., ge=1, le=MAX_POSITIVE_ID),
    kind: AppointmentKind = Query(...),
    target_date: date | None = Query(default=None, alias="date"),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    exclude_appointment_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> AvailabilityResponse:
    if db.get(Staff, staff_id) is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found.")

    if target_date is not None:
        d_from = target_date
        d_to = target_date
    elif from_date is not None and to_date is not None:
        if to_date < from_date:
            raise FieldValidationError({"to": "End date must be on or after start date."})
        if (to_date - from_date).days > 13:
            raise FieldValidationError({"to": "Date range cannot exceed 14 days."})
        d_from = from_date
        d_to = to_date
    else:
        raise FieldValidationError({"date": "Provide either date or both from and to dates."})

    days: list[AvailabilityDayOut] = []
    cursor = d_from
    while cursor <= d_to:
        slots = get_free_slots(
            db,
            branch_id=ctx.branch_id,
            branch_timezone=ctx.branch_timezone,
            staff_id=staff_id,
            target_date=cursor,
            kind=kind.value,
            exclude_appointment_id=exclude_appointment_id,
        )
        days.append(AvailabilityDayOut(date=cursor.isoformat(), slots=[SlotOut(**s) for s in slots]))
        cursor += timedelta(days=1)

    return AvailabilityResponse(staff_id=staff_id, kind=kind, days=days)


@router.get("/api/calendar/next-available", response_model=SlotOut | None)
def api_next_available(
    staff_id: int = Query(..., ge=1, le=MAX_POSITIVE_ID),
    kind: AppointmentKind = Query(...),
    from_date: date | None = Query(default=None),
    exclude_appointment_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> SlotOut | None:
    if db.get(Staff, staff_id) is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found.")
    slot = next_available(
        db,
        branch_id=ctx.branch_id,
        branch_timezone=ctx.branch_timezone,
        staff_id=staff_id,
        kind=kind.value,
        from_date=from_date,
        exclude_appointment_id=exclude_appointment_id,
    )
    return SlotOut(**slot) if slot else None


@router.get("/api/calendar/week", response_model=WeekResponseOut)
def api_calendar_week(
    start: date | None = Query(default=None),
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> WeekResponseOut:
    if start is None:
        local_today = branch_today_local(ctx.branch_timezone)
        start = local_today - timedelta(days=local_today.weekday())
    return get_week_schedule(db, ctx, week_start=start, staff_id=staff_id)


@router.get("/api/calendar/day", response_model=DayResponseOut)
def api_calendar_day(
    target_date: date | None = Query(default=None, alias="date"),
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> DayResponseOut:
    d = target_date or branch_today_local(ctx.branch_timezone)
    return get_day_schedule(db, ctx, target_date=d, staff_id=staff_id)


@router.get("/api/calendar/today", response_model=TodayQueueOut)
def api_calendar_today(
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> TodayQueueOut:
    return get_today_queue(db, ctx, staff_id=staff_id)


@router.post("/api/appointments", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def api_book_appointment(
    payload: AppointmentBookRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return book_appointment(db, ctx, payload)


@router.get("/api/appointments/{appointment_id}", response_model=AppointmentOut)
def api_get_appointment(
    appointment_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return get_appointment_detail(db, ctx, appointment_id)


@router.post("/api/appointments/{appointment_id}/reschedule", response_model=AppointmentOut)
def api_reschedule_appointment(
    appointment_id: PositiveId,
    payload: AppointmentRescheduleRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return reschedule_appointment(db, ctx, appointment_id, payload)


@router.post("/api/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def api_cancel_appointment(
    appointment_id: PositiveId,
    payload: AppointmentCancelRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return cancel_appointment(db, ctx, appointment_id, payload)


@router.post("/api/appointments/{appointment_id}/no-show", response_model=AppointmentOut)
def api_noshow_appointment(
    appointment_id: PositiveId,
    payload: AppointmentNoShowRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return mark_appointment_noshow(db, ctx, appointment_id, payload)


@router.post("/api/appointments/{appointment_id}/complete", response_model=AppointmentOut)
def api_complete_appointment(
    appointment_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    return complete_appointment(db, ctx, appointment_id)


@router.post("/api/appointments/{appointment_id}/check-in", response_model=CheckInResponseOut)
def api_checkin_appointment(
    appointment_id: PositiveId,
    payload: AppointmentCheckInRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> CheckInResponseOut:
    return check_in_appointment(db, ctx, appointment_id, payload)


@router.get("/api/episodes/{episode_id}/reassign-preview", response_model=ReassignPreviewOut)
def api_reassign_preview(
    episode_id: PositiveId,
    role: EpisodeClinicianRole = Query(
        ...,
        description="Clinician role to preview (reassignable roles: owner_doctor, treating_therapist; assessing_doctor is refused with 409 REASSIGN_ROLE_NOT_ALLOWED).",
    ),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> ReassignPreviewOut:
    """Preview upcoming booked appointments and current clinician for a reassignable episode role."""
    return get_reassign_preview(db, ctx, episode_id, role)


@router.post("/api/episodes/{episode_id}/reassign", response_model=ReassignClinicianResponseOut)
def api_reassign_clinician(
    episode_id: PositiveId,
    payload: ReassignClinicianRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> ReassignClinicianResponseOut:
    return reassign_episode_clinician(db, ctx, episode_id, payload)


@router.get("/api/patients/{patient_id}/episodes", response_model=list[EpisodeOut])
def api_patient_episodes(
    patient_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("patients.list", "view")),
    db: Session = Depends(get_db),
) -> list[EpisodeOut]:
    return list_patient_episodes(db, ctx, patient_id)
