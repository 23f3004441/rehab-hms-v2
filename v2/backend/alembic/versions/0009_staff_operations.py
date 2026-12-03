"""0009 staff operations tables.

Revision ID: 0009_staff_operations
Revises: 0008_pharmacy_stock_and_lab
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    AttendanceStatus,
    LeaveRequestStatus,
    PayrollRunStatus,
    PayslipLineKind,
    PayslipStatus,
    enum_values,
)

revision = "0009_staff_operations"
down_revision = "0008_pharmacy_stock_and_lab"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "working_hours",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("shift_label", sa.Text(), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("end_time > start_time", name=op.f("ck_working_hours_end_after_start")),
        sa.CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name=op.f("ck_working_hours_valid_to_after_from")),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name=op.f("ck_working_hours_weekday_range")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_working_hours_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_working_hours_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_working_hours_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_working_hours_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_working_hours")),
    )
    op.create_index(op.f("ix_working_hours_branch_id"), "working_hours", ["branch_id"], unique=False)
    op.create_index(op.f("ix_working_hours_created_by_staff_id"), "working_hours", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_working_hours_staff_id"), "working_hours", ["staff_id"], unique=False)
    op.create_index(op.f("ix_working_hours_updated_by_staff_id"), "working_hours", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "attendance",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("check_in", sa.DateTime(timezone=True), nullable=True),
        sa.Column("check_out", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("check_out IS NULL OR check_in IS NULL OR check_out >= check_in", name=op.f("ck_attendance_check_out_after_in")),
        sa.CheckConstraint(_in_list("status", enum_values(AttendanceStatus)), name=op.f("ck_attendance_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_attendance_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_attendance_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_attendance_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance")),
        sa.UniqueConstraint("staff_id", "attendance_date", name="uq_attendance_staff_date"),
    )
    op.create_index(op.f("ix_attendance_created_by_staff_id"), "attendance", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_attendance_staff_id"), "attendance", ["staff_id"], unique=False)
    op.create_index(op.f("ix_attendance_updated_by_staff_id"), "attendance", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "leave_request",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("leave_type_value", sa.Text(), nullable=False),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("decided_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(LeaveRequestStatus)), name=op.f("ck_leave_request_status_enum")),
        sa.CheckConstraint("to_date >= from_date", name=op.f("ck_leave_request_to_date_after_from_date")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_leave_request_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["decided_by_staff_id"], ["staff.id"], name=op.f("fk_leave_request_decided_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_leave_request_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_leave_request_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leave_request")),
    )
    op.create_index(op.f("ix_leave_request_created_by_staff_id"), "leave_request", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_leave_request_decided_by_staff_id"), "leave_request", ["decided_by_staff_id"], unique=False)
    op.create_index(op.f("ix_leave_request_staff_id"), "leave_request", ["staff_id"], unique=False)
    op.create_index(op.f("ix_leave_request_updated_by_staff_id"), "leave_request", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "salary_structure",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("base_paise", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("base_paise >= 0", name=op.f("ck_salary_structure_base_paise_non_negative")),
        sa.CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name=op.f("ck_salary_structure_valid_to_after_from")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_salary_structure_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_salary_structure_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_salary_structure_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_salary_structure")),
    )
    op.create_index(op.f("ix_salary_structure_created_by_staff_id"), "salary_structure", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_salary_structure_staff_id"), "salary_structure", ["staff_id"], unique=False)
    op.create_index(op.f("ix_salary_structure_updated_by_staff_id"), "salary_structure", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "payroll_run",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("month", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("run_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("length(month) = 7 AND substr(month, 5, 1) = '-'", name=op.f("ck_payroll_run_month_yyyy_mm")),
        sa.CheckConstraint(_in_list("status", enum_values(PayrollRunStatus)), name=op.f("ck_payroll_run_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_payroll_run_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_payroll_run_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_by_staff_id"], ["staff.id"], name=op.f("fk_payroll_run_run_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_payroll_run_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_run")),
        sa.UniqueConstraint("branch_id", "month", name="uq_payroll_run_branch_month"),
    )
    op.create_index(op.f("ix_payroll_run_branch_id"), "payroll_run", ["branch_id"], unique=False)
    op.create_index(op.f("ix_payroll_run_created_by_staff_id"), "payroll_run", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payroll_run_run_by_staff_id"), "payroll_run", ["run_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payroll_run_updated_by_staff_id"), "payroll_run", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "payslip",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("base_paise", sa.Integer(), nullable=False),
        sa.Column("net_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("base_paise >= 0", name=op.f("ck_payslip_base_paise_non_negative")),
        sa.CheckConstraint("net_paise >= 0", name=op.f("ck_payslip_net_paise_non_negative")),
        sa.CheckConstraint(_in_list("status", enum_values(PayslipStatus)), name=op.f("ck_payslip_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_payslip_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["payroll_run.id"], name=op.f("fk_payslip_run_id_payroll_run"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_payslip_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_payslip_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payslip")),
        sa.UniqueConstraint("run_id", "staff_id", name="uq_payslip_run_staff"),
    )
    op.create_index(op.f("ix_payslip_created_by_staff_id"), "payslip", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payslip_run_id"), "payslip", ["run_id"], unique=False)
    op.create_index(op.f("ix_payslip_staff_id"), "payslip", ["staff_id"], unique=False)
    op.create_index(op.f("ix_payslip_updated_by_staff_id"), "payslip", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "payslip_line",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("payslip_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise >= 0", name=op.f("ck_payslip_line_amount_paise_non_negative")),
        sa.CheckConstraint(_in_list("kind", enum_values(PayslipLineKind)), name=op.f("ck_payslip_line_kind_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_payslip_line_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payslip_id"], ["payslip.id"], name=op.f("fk_payslip_line_payslip_id_payslip"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_payslip_line_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payslip_line")),
    )
    op.create_index(op.f("ix_payslip_line_created_by_staff_id"), "payslip_line", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payslip_line_payslip_id"), "payslip_line", ["payslip_id"], unique=False)
    op.create_index(op.f("ix_payslip_line_updated_by_staff_id"), "payslip_line", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "performance_review",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("period", sa.Text(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewer_staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_performance_review_rating_range")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_performance_review_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_staff_id"], ["staff.id"], name=op.f("fk_performance_review_reviewer_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_performance_review_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_performance_review_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_performance_review")),
    )
    op.create_index(op.f("ix_performance_review_created_by_staff_id"), "performance_review", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_performance_review_reviewer_staff_id"), "performance_review", ["reviewer_staff_id"], unique=False)
    op.create_index(op.f("ix_performance_review_staff_id"), "performance_review", ["staff_id"], unique=False)
    op.create_index(op.f("ix_performance_review_updated_by_staff_id"), "performance_review", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "training",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_training_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_training_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_training")),
    )
    op.create_index(op.f("ix_training_created_by_staff_id"), "training", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_training_updated_by_staff_id"), "training", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "training_attendee",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("training_id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_training_attendee_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_training_attendee_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["training_id"], ["training.id"], name=op.f("fk_training_attendee_training_id_training"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_training_attendee")),
        sa.UniqueConstraint("training_id", "staff_id", name="uq_training_attendee_pair"),
    )
    op.create_index(op.f("ix_training_attendee_created_by_staff_id"), "training_attendee", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_training_attendee_staff_id"), "training_attendee", ["staff_id"], unique=False)
    op.create_index(op.f("ix_training_attendee_training_id"), "training_attendee", ["training_id"], unique=False)


def downgrade() -> None:
    op.drop_table("training_attendee")
    op.drop_table("training")
    op.drop_table("performance_review")
    op.drop_table("payslip_line")
    op.drop_table("payslip")
    op.drop_table("payroll_run")
    op.drop_table("salary_structure")
    op.drop_table("leave_request")
    op.drop_table("attendance")
    op.drop_table("working_hours")
