"""Pydantic schemas for HR (Attendance, Leave Requests, Salary & Payroll), Home Tiles, and Reports."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_due_date,
    validate_reason,
    validate_time_hhmm,
    validate_whole_int,
    validate_working_hours_date,
)
from app.models.enums import (
    AttendanceStatus,
    LeaveRequestStatus,
    PayrollRunStatus,
    PayslipLineKind,
    PayslipStatus,
)
from app.schemas.admin import resolve_paise

_RE_MONTH = re.compile(r"^[0-9]{4}-(?:0[1-9]|1[0-2])$")


class AttendanceMarkRequest(StrictRequestModel):
    staff_id: int
    attendance_date: date
    status: AttendanceStatus
    check_in_time: str | None = None
    check_out_time: str | None = None

    @field_validator("staff_id")
    @classmethod
    def _v_staff(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Staff ID")

    @field_validator("attendance_date", mode="before")
    @classmethod
    def _v_date(cls, v: Any) -> date:
        d = validate_due_date(v, required=True)
        assert d is not None
        return d

    @field_validator("check_in_time", "check_out_time")
    @classmethod
    def _v_hhmm(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        t = validate_time_hhmm(v, required=False, field_label="Time")
        return t.strftime("%H:%M") if t else None

    @model_validator(mode="after")
    def _v_order(self) -> "AttendanceMarkRequest":
        if self.check_in_time and self.check_out_time and self.check_out_time < self.check_in_time:
            raise ValueError("Check-out time must be on or after check-in time.")
        return self


class AttendanceOut(BaseModel):
    id: int | None = None
    staff_id: int
    staff_code: str
    staff_name: str
    designation: str | None = None
    attendance_date: date
    status: AttendanceStatus | None = None
    check_in: datetime | None = None
    check_out: datetime | None = None


class SelfLeaveRequestCreate(StrictRequestModel):
    leave_type_value: str
    from_date: date
    to_date: date
    reason: str

    @field_validator("leave_type_value")
    @classmethod
    def _v_type(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Leave type")
        assert val is not None
        return val

    @field_validator("from_date", "to_date", mode="before")
    @classmethod
    def _v_dates(cls, v: Any) -> date:
        d = validate_working_hours_date(v, required=True, field_label="Leave date")
        assert d is not None
        return d

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_range(self) -> "SelfLeaveRequestCreate":
        if self.to_date < self.from_date:
            raise ValueError("To date must be on or after from date.")
        return self


class LeaveDecisionRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class LeaveRequestOut(BaseModel):
    id: int
    staff_id: int
    staff_code: str
    staff_name: str
    leave_type_value: str
    from_date: date
    to_date: date
    status: LeaveRequestStatus
    reason: str | None = None
    decided_by_staff_name: str | None = None
    decided_at: datetime | None = None


class LeaveApproveResponseOut(BaseModel):
    leave: LeaveRequestOut
    clashing_appointments: list[dict[str, Any]] = Field(default_factory=list)


class SalaryStructureCreateRequest(StrictRequestModel):
    staff_id: int
    base_paise: int | None = None
    base_rupees: Decimal | int | str | None = None
    valid_from: date
    valid_to: date | None = None

    @field_validator("staff_id")
    @classmethod
    def _v_staff(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Staff ID")

    @field_validator("valid_from", mode="before")
    @classmethod
    def _v_from(cls, v: Any) -> date:
        d = validate_working_hours_date(v, required=True, field_label="Valid from")
        assert d is not None
        return d

    @field_validator("valid_to", mode="before")
    @classmethod
    def _v_to(cls, v: Any) -> date | None:
        return validate_working_hours_date(v, required=False, field_label="Valid to")

    @model_validator(mode="after")
    def _v_all(self) -> "SalaryStructureCreateRequest":
        resolve_paise(paise=self.base_paise, rupees=self.base_rupees, field_label="Base salary", required=True)
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError("Valid-to date must be on or after valid-from date.")
        return self


class SalaryStructureOut(BaseModel):
    id: int
    staff_id: int
    staff_code: str
    staff_name: str
    base_paise: int
    base_rupees: str
    valid_from: date
    valid_to: date | None = None


class PayrollRunCreateRequest(StrictRequestModel):
    month: str

    @field_validator("month")
    @classmethod
    def _v_month(cls, v: str) -> str:
        val = clean_text(v, min_length=7, max_length=7, allow_newlines=False, required=True, field_label="Month")
        assert val is not None
        if not _RE_MONTH.match(val):
            raise ValueError("Month must be in YYYY-MM format.")
        return val


class PayslipLineCreateRequest(StrictRequestModel):
    kind: PayslipLineKind
    label: str
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None

    @field_validator("label")
    @classmethod
    def _v_label(cls, v: str) -> str:
        val = clean_text(v, min_length=2, max_length=150, allow_newlines=False, required=True, field_label="Label")
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_amt(self) -> "PayslipLineCreateRequest":
        amt = resolve_paise(paise=self.amount_paise, rupees=self.amount_rupees, field_label="Amount", required=True)
        if amt is None or amt <= 0:
            raise ValueError("Line amount must be greater than zero.")
        return self


class PayslipLineOut(BaseModel):
    id: int
    kind: PayslipLineKind
    label: str
    amount_paise: int
    amount_rupees: str


class PayslipOut(BaseModel):
    id: int
    run_id: int
    month: str
    run_status: PayrollRunStatus
    staff_id: int
    staff_code: str
    staff_name: str
    base_paise: int
    base_rupees: str
    allowances_paise: int
    allowances_rupees: str
    deductions_paise: int
    deductions_rupees: str
    net_paise: int
    net_rupees: str
    status: PayslipStatus
    paid_at: datetime | None = None
    lines: list[PayslipLineOut] = Field(default_factory=list)


class PayrollRunOut(BaseModel):
    id: int
    branch_id: int
    month: str
    status: PayrollRunStatus
    run_by_staff_name: str
    created_at: datetime
    staff_count: int
    total_base_paise: int
    total_base_rupees: str
    total_net_paise: int
    total_net_rupees: str
    paid_count: int
    payslips: list[PayslipOut] = Field(default_factory=list)


# ---- Home Tiles & Reports ----


class HomeTileOut(BaseModel):
    id: str
    label: str
    value: str
    subtitle: str
    nav_view: str
    nav_tab: str | None = None
    tone: Literal["default", "soft", "notice", "success"] = "default"


class HomeSummaryOut(BaseModel):
    today: date
    branch_name: str
    my_attendance: AttendanceOut | None = None
    my_pending_leave_count: int
    tiles: list[HomeTileOut]


class ReportModeBreakdownOut(BaseModel):
    method_value: str
    collected_paise: int
    collected_rupees: str
    refunded_paise: int
    refunded_rupees: str
    net_paise: int
    net_rupees: str
    tx_count: int


class RevenueReportOut(BaseModel):
    date_from: date
    date_to: date
    total_invoiced_paise: int
    total_invoiced_rupees: str
    total_collected_paise: int
    total_collected_rupees: str
    total_advance_paise: int
    total_advance_rupees: str
    total_refunded_paise: int
    total_refunded_rupees: str
    net_collected_paise: int
    net_collected_rupees: str
    outstanding_dues_paise: int
    outstanding_dues_rupees: str
    advance_held_paise: int
    advance_held_rupees: str
    waived_paise: int
    waived_rupees: str
    by_mode: list[ReportModeBreakdownOut]


class CountBucketOut(BaseModel):
    key: str
    label: str
    count: int


class ClinicianWorkloadOut(BaseModel):
    staff_id: int
    staff_name: str
    total_appointments: int
    completed_count: int
    no_show_count: int


class OperationsReportOut(BaseModel):
    date_from: date
    date_to: date
    new_patients_count: int
    episodes_opened_count: int
    total_appointments: int
    followups_due: int
    followups_done: int
    appointments_by_status: list[CountBucketOut]
    appointments_by_kind: list[CountBucketOut]
    clinician_workload: list[ClinicianWorkloadOut]


class PharmacyStockItemReportOut(BaseModel):
    item_code: str
    item_name: str
    kind: str
    unit: str
    qty_on_hand: int
    reorder_level: int
    low_stock: bool
    stock_value_paise: int
    stock_value_rupees: str


class PharmacyExpiringBatchOut(BaseModel):
    item_code: str
    item_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int


class PharmacyReportOut(BaseModel):
    date_from: date
    date_to: date
    total_active_items: int
    low_stock_count: int
    total_stock_value_paise: int
    total_stock_value_rupees: str
    prescriptions_total: int
    prescriptions_dispensed: int
    dispense_units_total: int
    po_total_count: int
    po_ordered_value_paise: int
    po_ordered_value_rupees: str
    items: list[PharmacyStockItemReportOut]
    expiring_batches: list[PharmacyExpiringBatchOut]


class LabHrReportOut(BaseModel):
    date_from: date
    date_to: date
    lab_requests_total: int
    lab_requests_by_status: list[CountBucketOut]
    external_referrals_sent: int
    external_referrals_received: int
    abnormal_results_count: int
    attendance_by_status: list[CountBucketOut]
    leave_requests_by_status: list[CountBucketOut]
    latest_payroll_month: str | None = None
    latest_payroll_net_paise: int
    latest_payroll_net_rupees: str
    latest_payroll_paid_count: int
    latest_payroll_staff_count: int
