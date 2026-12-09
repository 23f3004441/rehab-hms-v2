"""Canonical slot availability engine for HosPAI Rehab v2 (computed live, never stored)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import LEVEL_RANK
from app.core.settings_registry import get_setting
from app.models.clinical import Appointment
from app.models.enums import (
    AppointmentKind,
    AppointmentStatus,
    LeaveRequestStatus,
    StaffStatus,
)
from app.models.foundation import (
    Holiday,
    Permission,
    Role,
    RolePermission,
    Staff,
    StaffBranch,
    StaffRole,
)
from app.models.staff_ops import LeaveRequest, WorkingHours

WEEKDAY_NAMES: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

ACTIVE_SLOT_STATUSES: tuple[str, ...] = (
    AppointmentStatus.BOOKED.value,
    AppointmentStatus.ARRIVED.value,
    AppointmentStatus.IN_PROGRESS.value,
)

BOOKABLE_KINDS_C1: frozenset[str] = frozenset(
    {
        AppointmentKind.ASSESSMENT.value,
        AppointmentKind.RECONSULTATION.value,
        AppointmentKind.FOLLOW_UP.value,
    }
)


def branch_tz(branch_timezone: str) -> ZoneInfo:
    return ZoneInfo(branch_timezone)


def branch_now_local(branch_timezone: str) -> datetime:
    return utc_now().astimezone(branch_tz(branch_timezone))


def branch_today_local(branch_timezone: str) -> date:
    return branch_now_local(branch_timezone).date()


def local_to_utc(target_date: date, target_time: time, branch_timezone: str) -> datetime:
    return datetime.combine(target_date, target_time, tzinfo=branch_tz(branch_timezone)).astimezone(timezone.utc)


def utc_to_local(dt: datetime, branch_timezone: str) -> datetime:
    return ensure_utc(dt).astimezone(branch_tz(branch_timezone))


def slot_minutes_for_kind(db: Session, branch_id: int, kind: str) -> int:
    if kind in (AppointmentKind.ASSESSMENT.value, AppointmentKind.RECONSULTATION.value):
        return int(get_setting(db, branch_id, "slot_minutes_assessment"))
    if kind == AppointmentKind.FOLLOW_UP.value:
        return int(get_setting(db, branch_id, "slot_minutes_followup"))
    if kind == AppointmentKind.SESSION.value:
        return int(get_setting(db, branch_id, "slot_minutes_session"))
    if kind == AppointmentKind.HOME_VISIT.value:
        return int(get_setting(db, branch_id, "slot_minutes_home_visit"))
    raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_KIND", f"Unsupported appointment kind: {kind}")


def required_permission_for_kind(kind: str) -> str:
    if kind in (
        AppointmentKind.ASSESSMENT.value,
        AppointmentKind.RECONSULTATION.value,
        AppointmentKind.FOLLOW_UP.value,
    ):
        return "assessment"
    if kind in (AppointmentKind.SESSION.value, AppointmentKind.HOME_VISIT.value):
        return "sessions"
    raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_KIND", f"Unsupported appointment kind: {kind}")


def _staff_role_permissions(db: Session, staff_ids: list[int]) -> dict[int, list[tuple[str, bool, dict[str, str]]]]:
    """Return active roles and per-role permissions for each staff ID (never merged across roles)."""
    if not staff_ids:
        return {}
    rows = db.execute(
        select(
            StaffRole.staff_id,
            Role.id,
            Role.name,
            Role.is_system,
            Permission.key,
            RolePermission.level,
        )
        .join(Role, Role.id == StaffRole.role_id)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, Permission.id == RolePermission.permission_id)
        .where(
            StaffRole.staff_id.in_(staff_ids),
            Role.is_active.is_(True),
        )
        .order_by(StaffRole.staff_id.asc(), Role.id.asc())
    ).all()

    by_staff_role: dict[int, dict[int, tuple[str, bool, dict[str, str]]]] = {sid: {} for sid in staff_ids}
    for sid, role_id, role_name, is_system, pkey, lvl in rows:
        staff_roles = by_staff_role[sid]
        if role_id not in staff_roles:
            staff_roles[role_id] = (role_name, bool(is_system), {})
        if pkey and lvl:
            staff_roles[role_id][2][pkey] = lvl

    return {sid: list(role_dict.values()) for sid, role_dict in by_staff_role.items()}


def _is_admin_role(role_name: str, is_system: bool, role_perms: dict[str, str]) -> bool:
    if is_system or role_name.strip().lower() == "admin":
        return True
    return LEVEL_RANK.get(role_perms.get("admin", "none"), 0) >= LEVEL_RANK["view"]


def _role_is_doctor(role_name: str, is_system: bool, role_perms: dict[str, str]) -> bool:
    """Doctor detection on a single active role: excludes system/Admin roles and Therapists."""
    if _is_admin_role(role_name, is_system, role_perms):
        return False
    if role_name.strip().lower() == "doctor":
        return True
    return (
        LEVEL_RANK.get(role_perms.get("assessment", "none"), 0) >= LEVEL_RANK["edit"]
        and LEVEL_RANK.get(role_perms.get("careplan.clinical", "none"), 0) >= LEVEL_RANK["edit"]
        and LEVEL_RANK.get(role_perms.get("progress_discharge", "none"), 0) >= LEVEL_RANK["edit"]
    )


def _role_is_therapist(role_name: str, is_system: bool, role_perms: dict[str, str]) -> bool:
    """Therapist detection on a single active role: excludes system/Admin roles."""
    if _is_admin_role(role_name, is_system, role_perms):
        return False
    if role_name.strip().lower() == "therapist":
        return True
    return LEVEL_RANK.get(role_perms.get("sessions", "none"), 0) >= LEVEL_RANK["edit"]


def _roles_allow_kind(roles_data: list[tuple[str, bool, dict[str, str]]], kind: str) -> bool:
    """Canonical single bookability check reused across dropdowns, booking, reschedule, and calendar."""
    if kind in BOOKABLE_KINDS_C1:
        return any(_role_is_doctor(name, is_sys, perms) for name, is_sys, perms in roles_data)
    if kind in (AppointmentKind.SESSION.value, AppointmentKind.HOME_VISIT.value):
        return any(_role_is_therapist(name, is_sys, perms) for name, is_sys, perms in roles_data)
    raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_KIND", f"Unsupported appointment kind: {kind}")


def list_bookable_staff(db: Session, *, branch_id: int, kind: str) -> list[dict[str, Any]]:
    """Return active branch staff whose active clinical roles allow booking for `kind`."""
    if kind not in BOOKABLE_KINDS_C1 and kind not in (
        AppointmentKind.SESSION.value,
        AppointmentKind.HOME_VISIT.value,
    ):
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_KIND", f"Unsupported appointment kind: {kind}")

    staff_rows = db.scalars(
        select(Staff)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(
            Staff.status == StaffStatus.ACTIVE.value,
            StaffBranch.branch_id == branch_id,
        )
        .order_by(Staff.full_name.asc(), Staff.id.asc())
    ).all()
    if not staff_rows:
        return []
    staff_ids = [s.id for s in staff_rows]
    role_perm_map = _staff_role_permissions(db, staff_ids)

    out: list[dict[str, Any]] = []
    for st in staff_rows:
        roles_data = role_perm_map.get(st.id, [])
        if _roles_allow_kind(roles_data, kind):
            out.append(
                {
                    "id": st.id,
                    "code": st.code,
                    "full_name": st.full_name,
                    "designation": st.designation,
                    "roles": [name for name, _sys, _perms in roles_data],
                }
            )
    return out


def is_staff_bookable(db: Session, *, branch_id: int, staff_id: int, kind: str) -> bool:
    """Single source of truth for whether `staff_id` is bookable for appointment `kind`."""
    st = db.scalar(
        select(Staff)
        .join(StaffBranch, StaffBranch.staff_id == Staff.id)
        .where(
            Staff.id == staff_id,
            Staff.status == StaffStatus.ACTIVE.value,
            StaffBranch.branch_id == branch_id,
        )
        .limit(1)
    )
    if st is None:
        return False
    role_perm_map = _staff_role_permissions(db, [staff_id])
    return _roles_allow_kind(role_perm_map.get(staff_id, []), kind)


def is_staff_schedulable(db: Session, *, branch_id: int, staff_id: int) -> bool:
    """Return True if `staff_id` is active in branch and holds an active Doctor or Therapist role."""
    return is_staff_bookable(
        db, branch_id=branch_id, staff_id=staff_id, kind=AppointmentKind.ASSESSMENT.value
    ) or is_staff_bookable(
        db, branch_id=branch_id, staff_id=staff_id, kind=AppointmentKind.SESSION.value
    )


def is_staff_permitted_for_role(db: Session, *, branch_id: int, staff_id: int, role: str) -> bool:
    """Validate whether `staff_id` can hold `assessing_doctor`, `owner_doctor`, or `treating_therapist`."""
    kind = (
        AppointmentKind.ASSESSMENT.value
        if role in ("assessing_doctor", "owner_doctor")
        else AppointmentKind.SESSION.value
    )
    return is_staff_bookable(db, branch_id=branch_id, staff_id=staff_id, kind=kind)


def get_centre_day_window(db: Session, *, branch_id: int, weekday: int) -> tuple[time, time] | None:
    centre_hours = get_setting(db, branch_id, "centre_hours")
    day_cfg = centre_hours.get(WEEKDAY_NAMES[weekday]) or {}
    op = day_cfg.get("open")
    cl = day_cfg.get("close")
    if not op or not cl:
        return None
    t_open = time.fromisoformat(op)
    t_close = time.fromisoformat(cl)
    if t_close <= t_open:
        return None
    return t_open, t_close


def get_staff_working_windows(
    db: Session,
    *,
    branch_id: int,
    staff_id: int,
    target_date: date,
) -> list[tuple[time, time]]:
    """Intersect staff valid working hours for `target_date` with branch `centre_hours`."""
    centre_win = get_centre_day_window(db, branch_id=branch_id, weekday=target_date.weekday())
    if centre_win is None:
        return []
    c_open, c_close = centre_win

    wh_rows = db.scalars(
        select(WorkingHours)
        .where(
            WorkingHours.staff_id == staff_id,
            WorkingHours.branch_id == branch_id,
            WorkingHours.weekday == target_date.weekday(),
            WorkingHours.valid_from <= target_date,
            or_(WorkingHours.valid_to.is_(None), WorkingHours.valid_to >= target_date),
        )
        .order_by(WorkingHours.start_time.asc(), WorkingHours.id.asc())
    ).all()

    windows: list[tuple[time, time]] = []
    for wh in wh_rows:
        s_t = max(wh.start_time, c_open)
        e_t = min(wh.end_time, c_close)
        if e_t <= s_t:
            continue
        if wh.break_start is not None and wh.break_end is not None and wh.break_start < e_t and wh.break_end > s_t:
            if wh.break_start > s_t:
                windows.append((s_t, min(e_t, wh.break_start)))
            if wh.break_end < e_t:
                windows.append((max(s_t, wh.break_end), e_t))
        else:
            windows.append((s_t, e_t))
    return windows


def get_free_slots(
    db: Session,
    *,
    branch_id: int,
    branch_timezone: str,
    staff_id: int,
    target_date: date,
    kind: str,
    exclude_appointment_id: int | None = None,
) -> list[dict[str, Any]]:
    """Compute exact free start slots for `(staff_id, target_date, kind)` on the branch grid."""
    tz = branch_tz(branch_timezone)
    local_now = utc_now().astimezone(tz)
    local_today = local_now.date()
    horizon = int(get_setting(db, branch_id, "booking_horizon_days"))
    max_date = local_today + timedelta(days=horizon)

    if target_date < local_today or target_date > max_date:
        return []
    if not is_staff_bookable(db, branch_id=branch_id, staff_id=staff_id, kind=kind):
        return []

    holiday = db.scalar(
        select(Holiday.id).where(
            Holiday.branch_id == branch_id,
            Holiday.holiday_date == target_date,
        )
    )
    if holiday is not None:
        return []

    on_leave = db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.staff_id == staff_id,
            LeaveRequest.status == LeaveRequestStatus.APPROVED.value,
            LeaveRequest.from_date <= target_date,
            LeaveRequest.to_date >= target_date,
        )
    )
    if on_leave is not None:
        return []

    windows = get_staff_working_windows(
        db,
        branch_id=branch_id,
        staff_id=staff_id,
        target_date=target_date,
    )
    if not windows:
        return []

    grid_minutes = int(get_setting(db, branch_id, "calendar_grid_minutes"))
    duration_minutes = slot_minutes_for_kind(db, branch_id, kind)

    day_midnight_local = datetime.combine(target_date, time(0, 0), tzinfo=tz)
    day_start_utc = day_midnight_local.astimezone(timezone.utc)
    day_end_utc = (day_midnight_local + timedelta(days=1)).astimezone(timezone.utc)

    busy_stmt = (
        select(Appointment)
        .where(
            Appointment.staff_id == staff_id,
            Appointment.status.in_(ACTIVE_SLOT_STATUSES),
            Appointment.starts_at < day_end_utc,
            Appointment.ends_at > day_start_utc,
        )
        .order_by(Appointment.starts_at.asc())
    )
    if exclude_appointment_id is not None:
        busy_stmt = busy_stmt.where(Appointment.id != exclude_appointment_id)
    busy_rows = db.scalars(busy_stmt).all()
    busy_intervals = [
        (ensure_utc(a.starts_at), ensure_utc(a.ends_at)) for a in busy_rows
    ]

    window_minutes = [
        (w_s.hour * 60 + w_s.minute, w_e.hour * 60 + w_e.minute)
        for w_s, w_e in windows
    ]

    slots: list[dict[str, Any]] = []
    for m in range(0, 24 * 60, grid_minutes):
        end_m = m + duration_minutes
        if end_m > 24 * 60:
            continue
        if not any(m >= ws and end_m <= we for ws, we in window_minutes):
            continue
        s_local = day_midnight_local + timedelta(minutes=m)
        if target_date == local_today and s_local <= local_now:
            continue
        e_local = s_local + timedelta(minutes=duration_minutes)
        s_utc = s_local.astimezone(timezone.utc)
        e_utc = e_local.astimezone(timezone.utc)
        if any(bs < e_utc and be > s_utc for bs, be in busy_intervals):
            continue
        slots.append(
            {
                "date": target_date.isoformat(),
                "start_time": s_local.strftime("%H:%M"),
                "end_time": e_local.strftime("%H:%M"),
                "starts_at": s_utc,
                "ends_at": e_utc,
                "duration_minutes": duration_minutes,
            }
        )
    return slots


def next_available(
    db: Session,
    *,
    branch_id: int,
    branch_timezone: str,
    staff_id: int,
    kind: str,
    from_date: date | None = None,
    exclude_appointment_id: int | None = None,
) -> dict[str, Any] | None:
    """Search forward day-by-day up to `booking_horizon_days` for the first free slot."""
    local_today = branch_today_local(branch_timezone)
    horizon = int(get_setting(db, branch_id, "booking_horizon_days"))
    max_date = local_today + timedelta(days=horizon)
    cursor = max(from_date or local_today, local_today)

    while cursor <= max_date:
        day_slots = get_free_slots(
            db,
            branch_id=branch_id,
            branch_timezone=branch_timezone,
            staff_id=staff_id,
            target_date=cursor,
            kind=kind,
            exclude_appointment_id=exclude_appointment_id,
        )
        if day_slots:
            return day_slots[0]
        cursor += timedelta(days=1)
    return None
