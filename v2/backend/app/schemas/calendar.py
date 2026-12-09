"""Pydantic v2 request and response schemas for Calendar, Booking, Episodes, Follow-ups, Working Hours & Leave."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_due_date,
    validate_reason,
    validate_time_hhmm,
    validate_weekday,
    validate_whole_int,
    validate_working_hours_date,
)
from app.models.enums import (
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    EpisodeClinicianRole,
    EpisodeStatus,
    FollowupStatus,
    LeaveRequestStatus,
)


class BookableStaffOut(BaseModel):
    id: int
    code: str
    full_name: str
    designation: str | None
    roles: list[str] = Field(default_factory=list)


class SlotOut(BaseModel):
    date: str
    start_time: str
    end_time: str
    starts_at: datetime
    ends_at: datetime
    duration_minutes: int


class AvailabilityDayOut(BaseModel):
    date: str
    slots: list[SlotOut] = Field(default_factory=list)


class AvailabilityResponse(BaseModel):
    staff_id: int
    kind: AppointmentKind
    days: list[AvailabilityDayOut] = Field(default_factory=list)


class AppointmentBookRequest(StrictRequestModel):
    patient_id: int
    kind: Literal["assessment", "reconsultation", "follow_up"]
    staff_id: int
    date: date
    start_time: str
    location: AppointmentLocation = AppointmentLocation.OPD
    followup_id: int | None = None

    @field_validator("patient_id", "staff_id", mode="before")
    @classmethod
    def _v_pos_id(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("followup_id", mode="before")
    @classmethod
    def _v_fu_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Follow-up ID")

    @field_validator("start_time")
    @classmethod
    def _v_start_time(cls, v: str) -> str:
        t = validate_time_hhmm(v, required=True, field_label="Start time")
        assert t is not None
        return t.strftime("%H:%M")


class AppointmentRescheduleRequest(StrictRequestModel):
    date: date
    start_time: str
    staff_id: int | None = None
    reason: str

    @field_validator("staff_id", mode="before")
    @classmethod
    def _v_staff_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Staff ID")

    @field_validator("start_time")
    @classmethod
    def _v_start_time(cls, v: str) -> str:
        t = validate_time_hhmm(v, required=True, field_label="Start time")
        assert t is not None
        return t.strftime("%H:%M")

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class AppointmentCancelRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class AppointmentNoShowRequest(StrictRequestModel):
    reason: str | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str | None) -> str | None:
        return validate_reason(v, min_length=10, max_length=500, required=False)


class AppointmentCheckInRequest(StrictRequestModel):
    episode_choice: Literal["continue_open", "reopen", "new"] | None = None


class AppointmentOut(BaseModel):
    id: int
    code: str
    branch_id: int
    staff_id: int
    staff_name: str
    patient_id: int | None
    patient_code: str | None
    patient_name: str
    patient_age: int | None = None
    patient_sex: str | None = None
    patient_masked_phone: str | None = None
    is_busy: bool = False
    episode_id: int | None = None
    followup_id: int | None = None
    kind: AppointmentKind
    location: AppointmentLocation
    status: AppointmentStatus
    starts_at: datetime
    ends_at: datetime
    local_date: str
    local_start_time: str
    local_end_time: str
    cancel_reason: str | None = None
    checked_in_at: datetime | None = None
    checked_in_by_staff_id: int | None = None
    not_arrived_yet: bool = False
    missed_appointments_count: int = 0
    noshow_limit: int = 3
    missed_warning: str | None = None


class TodayQueueOut(BaseModel):
    local_date: str
    local_time: str
    booked: list[AppointmentOut] = Field(default_factory=list)
    arrived: list[AppointmentOut] = Field(default_factory=list)
    no_show: list[AppointmentOut] = Field(default_factory=list)
    cancelled: list[AppointmentOut] = Field(default_factory=list)


class WeekWorkingBlockOut(BaseModel):
    staff_id: int
    weekday: int
    start_time: str
    end_time: str
    break_start: str | None = None
    break_end: str | None = None
    shift_label: str | None = None


class DayWorkingBlockOut(BaseModel):
    staff_id: int
    start_time: str
    end_time: str
    break_start: str | None = None
    break_end: str | None = None
    shift_label: str | None = None


class WeekLeaveBlockOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    leave_type_value: str
    from_date: date
    to_date: date
    status: LeaveRequestStatus


class WeekHolidayOut(BaseModel):
    id: int
    holiday_date: date
    name: str


class WeekResponseOut(BaseModel):
    week_start: date
    week_end: date
    branch_today: date
    branch_time: str
    grid_minutes: int
    centre_hours: dict[str, dict[str, str | None]]
    staff: list[BookableStaffOut]
    holidays: list[WeekHolidayOut]
    leave_blocks: list[WeekLeaveBlockOut]
    working_hours_blocks: list[WeekWorkingBlockOut]
    appointments: list[AppointmentOut]


class DayResponseOut(BaseModel):
    date: date
    branch_today: date
    branch_time: str
    grid_minutes: int
    centre_hours: dict[str, str | None]
    is_holiday: bool = False
    holiday_name: str | None = None
    staff: list[BookableStaffOut]
    leave_blocks: list[WeekLeaveBlockOut]
    working_hours_blocks: list[DayWorkingBlockOut]
    appointments: list[AppointmentOut]


class EpisodeClinicianOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    staff_code: str
    role: EpisodeClinicianRole
    from_at: datetime
    to_at: datetime | None = None


class EpisodeOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int
    episode_no: int
    title: str
    status: EpisodeStatus
    opened_at: datetime
    closed_at: datetime | None = None
    close_reason: str | None = None
    clinicians: list[EpisodeClinicianOut] = Field(default_factory=list)
    upcoming_booked_appointments: list[AppointmentOut] = Field(default_factory=list)


class CheckInResponseOut(BaseModel):
    appointment: AppointmentOut
    episode: EpisodeOut | None = None
    episode_action: str
    message: str


class AppointmentReassignDecision(StrictRequestModel):
    appointment_id: int
    action: Literal["keep", "move"]

    @field_validator("appointment_id", mode="before")
    @classmethod
    def _v_appt_id(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Appointment ID")


class ReassignClinicianRequest(StrictRequestModel):
    role: EpisodeClinicianRole
    new_staff_id: int
    reason: str
    move_future_appointments: bool = True
    appointments: list[AppointmentReassignDecision] | None = Field(default=None, max_length=50)

    @field_validator("new_staff_id", mode="before")
    @classmethod
    def _v_new_staff(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Staff ID")

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class UnmovedAppointmentOut(BaseModel):
    appointment_id: int
    code: str
    local_date: str
    local_start_time: str
    reason: str


class ReassignClinicianResponseOut(BaseModel):
    episode: EpisodeOut
    moved_appointment_ids: list[int] = Field(default_factory=list)
    kept_appointment_ids: list[int] = Field(default_factory=list)
    unmoved_appointments: list[UnmovedAppointmentOut] = Field(default_factory=list)


class ReassignPreviewOut(BaseModel):
    episode_id: int
    episode_code: str
    role: EpisodeClinicianRole
    current_staff_id: int | None = None
    current_staff_name: str | None = None
    upcoming_booked_appointments: list[AppointmentOut] = Field(default_factory=list)
    arrived_today_count: int = 0


# ---- Follow-ups Due ----


class FollowupOut(BaseModel):
    id: int
    patient_id: int
    patient_code: str
    patient_name: str
    patient_masked_phone: str
    episode_id: int
    episode_code: str
    check_label: str
    due_on: date
    status: FollowupStatus
    appointment_id: int | None = None
    overdue: bool = False
    reminder_count: int = 0
    last_reminder_at: datetime | None = None
    outcome_notes: str | None = None


class FollowupPageOut(BaseModel):
    items: list[FollowupOut] = Field(default_factory=list)
    total: int
    page: int
    page_size: int


class FollowupReminderCreateRequest(StrictRequestModel):
    note: str

    @field_validator("note")
    @classmethod
    def _v_note(cls, v: str) -> str:
        val = clean_text(v, min_length=5, max_length=500, allow_newlines=True, required=True, field_label="Reminder note")
        assert val is not None
        return val


class FollowupReminderOut(BaseModel):
    id: int
    followup_id: int
    at: datetime
    by_staff_id: int
    by_staff_name: str
    channel: str
    note: str | None = None


class FollowupUnreachableRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class FollowupMoveDueDateRequest(StrictRequestModel):
    due_on: date
    reason: str

    @field_validator("due_on", mode="before")
    @classmethod
    def _v_due(cls, v: date | str) -> date:
        d = validate_due_date(v, required=True)
        assert d is not None
        return d

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


# ---- Working Hours & Leave ----


class WorkingHoursRowIn(StrictRequestModel):
    weekday: int
    start_time: str
    end_time: str
    break_start: str | None = None
    break_end: str | None = None
    shift_label: str | None = None
    valid_from: date
    valid_to: date | None = None

    @field_validator("weekday", mode="before")
    @classmethod
    def _v_wd(cls, v: int) -> int:
        return validate_weekday(v)

    @field_validator("start_time", "end_time")
    @classmethod
    def _v_t(cls, v: str) -> str:
        t = validate_time_hhmm(v, required=True, field_label="Shift time")
        assert t is not None
        return t.strftime("%H:%M")

    @field_validator("break_start", "break_end")
    @classmethod
    def _v_bt(cls, v: str | None) -> str | None:
        if v is None:
            return None
        t = validate_time_hhmm(v, required=False, field_label="Break time")
        return t.strftime("%H:%M") if t is not None else None

    @field_validator("shift_label")
    @classmethod
    def _v_label(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=False, field_label="Shift label")

    @field_validator("valid_from", mode="before")
    @classmethod
    def _v_vf(cls, v: date | str) -> date:
        d = validate_working_hours_date(v, required=True, field_label="Valid from date")
        assert d is not None
        return d

    @field_validator("valid_to", mode="before")
    @classmethod
    def _v_vt(cls, v: date | str | None) -> date | None:
        return validate_working_hours_date(v, required=False, field_label="Valid to date")

    @model_validator(mode="after")
    def _v_order(self) -> "WorkingHoursRowIn":
        if self.end_time <= self.start_time:
            raise ValueError("Shift end_time must be after start_time.")
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError("valid_to must be on or after valid_from.")
        return self


class WorkingHoursReplaceRequest(StrictRequestModel):
    rows: list[WorkingHoursRowIn] = Field(default_factory=list, max_length=70)


class WorkingHoursRowOut(BaseModel):
    id: int
    staff_id: int
    branch_id: int
    weekday: int
    start_time: str
    end_time: str
    break_start: str | None = None
    break_end: str | None = None
    shift_label: str | None = None
    valid_from: date
    valid_to: date | None = None


class ScheduleClashOut(BaseModel):
    appointment_id: int
    code: str
    patient_name: str
    local_date: str
    local_start_time: str
    local_end_time: str
    kind: AppointmentKind


class WorkingHoursReplaceResponse(BaseModel):
    rows: list[WorkingHoursRowOut]
    warnings: list[ScheduleClashOut] = Field(default_factory=list)


class WorkingHoursCopyRequest(StrictRequestModel):
    from_staff_id: int
    to_staff_ids: list[int] = Field(min_length=1, max_length=50)
    mode: Literal["replace", "add"]

    @field_validator("from_staff_id", mode="before")
    @classmethod
    def _v_from_id(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Source staff ID")

    @field_validator("to_staff_ids", mode="before")
    @classmethod
    def _v_to_ids(cls, v: list[int]) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("Target staff IDs must be a list.")
        if len(v) < 1 or len(v) > 50:
            raise ValueError("Select between 1 and 50 target staff members.")
        cleaned = [validate_whole_int(x, minimum=1, field_label="Target staff ID") for x in v]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Duplicate staff members in target list.")
        return cleaned

    @model_validator(mode="after")
    def _v_not_self(self) -> "WorkingHoursCopyRequest":
        if self.from_staff_id in self.to_staff_ids:
            raise ValueError("Source staff member cannot be included in target staff list.")
        return self


class WorkingHoursCopyTargetOut(BaseModel):
    staff_id: int
    staff_name: str
    copied_count: int
    warnings: list[ScheduleClashOut] = Field(default_factory=list)


class WorkingHoursCopyResponse(BaseModel):
    mode: Literal["replace", "add"]
    from_staff_id: int
    targets: list[WorkingHoursCopyTargetOut] = Field(default_factory=list)


class LeaveCreateRequest(StrictRequestModel):
    staff_id: int
    leave_type_value: str
    from_date: date
    to_date: date
    reason: str

    @field_validator("staff_id", mode="before")
    @classmethod
    def _v_staff(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Staff ID")

    @field_validator("leave_type_value")
    @classmethod
    def _v_ltype(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Leave type")
        assert val is not None
        return val

    @field_validator("from_date", mode="before")
    @classmethod
    def _v_fd(cls, v: date | str) -> date:
        d = validate_working_hours_date(v, required=True, field_label="From date")
        assert d is not None
        return d

    @field_validator("to_date", mode="before")
    @classmethod
    def _v_td(cls, v: date | str) -> date:
        d = validate_working_hours_date(v, required=True, field_label="To date")
        assert d is not None
        return d

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_dates(self) -> "LeaveCreateRequest":
        if self.to_date < self.from_date:
            raise ValueError("to_date must be on or after from_date.")
        return self


class LeaveCancelRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class LeaveOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    leave_type_value: str
    from_date: date
    to_date: date
    status: LeaveRequestStatus
    reason: str | None = None
    decided_by_staff_id: int | None = None
    decided_at: datetime | None = None


class LeaveCreateResponse(BaseModel):
    leave: LeaveOut
    clashing_appointments: list[ScheduleClashOut] = Field(default_factory=list)
