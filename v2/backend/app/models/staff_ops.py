"""Domain 3I: Staff Operations SQLAlchemy models (10 tables)."""
from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Boolean,
    Integer,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, non_negative_paise_check
from app.models.enums import (
    AttendanceStatus,
    LeaveRequestStatus,
    PayComponentKind,
    PayrollRunStatus,
    PayslipLineKind,
    PayslipStatus,
    enum_check,
)


class WorkingHours(FullAuditMixin, Base):
    __tablename__ = "working_hours"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    break_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    break_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    shift_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="valid_to_after_from"),
        CheckConstraint(
            "(break_start IS NULL AND break_end IS NULL) OR (break_start IS NOT NULL AND break_end IS NOT NULL)",
            name="break_both_or_neither",
        ),
        CheckConstraint(
            "break_start IS NULL OR (break_start > start_time AND break_end > break_start AND break_end < end_time)",
            name="break_inside_shift",
        ),
    )


class Attendance(FullAuditMixin, Base):
    __tablename__ = "attendance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        enum_check("status", AttendanceStatus),
        CheckConstraint("check_out IS NULL OR check_in IS NULL OR check_out >= check_in", name="check_out_after_in"),
        UniqueConstraint("staff_id", "attendance_date", name="uq_attendance_staff_date"),
    )


class LeaveRequest(FullAuditMixin, Base):
    __tablename__ = "leave_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    leave_type_value: Mapped[str] = mapped_column(Text, nullable=False)
    from_date: Mapped[date] = mapped_column(Date, nullable=False)
    to_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=LeaveRequestStatus.REQUESTED.value)
    decided_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", LeaveRequestStatus),
        CheckConstraint("to_date >= from_date", name="to_date_after_from_date"),
    )


class SalaryStructure(FullAuditMixin, Base):
    __tablename__ = "salary_structure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    base_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (
        non_negative_paise_check("base_paise"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="valid_to_after_from"),
    )


class PayrollRun(FullAuditMixin, Base):
    __tablename__ = "payroll_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    month: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PayrollRunStatus.DRAFT.value)
    run_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (
        enum_check("status", PayrollRunStatus),
        CheckConstraint("length(month) = 7 AND substr(month, 5, 1) = '-'", name="month_yyyy_mm"),
        UniqueConstraint("branch_id", "month", name="uq_payroll_run_branch_month"),
    )


class Payslip(FullAuditMixin, Base):
    __tablename__ = "payslip"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payroll_run.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    base_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    net_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PayslipStatus.DRAFT.value)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        enum_check("status", PayslipStatus),
        non_negative_paise_check("base_paise"),
        non_negative_paise_check("net_paise"),
        UniqueConstraint("run_id", "staff_id", name="uq_payslip_run_staff"),
    )


class PayslipLine(FullAuditMixin, Base):
    __tablename__ = "payslip_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payslip_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payslip.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        enum_check("kind", PayslipLineKind),
        non_negative_paise_check("amount_paise"),
    )


class PerformanceReview(FullAuditMixin, Base):
    __tablename__ = "performance_review"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    period: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)


class Training(FullAuditMixin, Base):
    __tablename__ = "training"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    held_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class TrainingAttendee(CreatedAuditMixin, Base):
    __tablename__ = "training_attendee"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    training_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("training.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("training_id", "staff_id", name="uq_training_attendee_pair"),)


class StaffPayComponent(FullAuditMixin, Base):
    """Default allowance or deduction on a staff member (read by payroll in the HR phase)."""

    __tablename__ = "staff_pay_component"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", PayComponentKind),
        non_negative_paise_check("amount_paise"),
        CheckConstraint("length(trim(name)) > 0", name="name_non_empty"),
        UniqueConstraint("staff_id", "kind", "name", name="uq_staff_pay_component_name"),
    )
