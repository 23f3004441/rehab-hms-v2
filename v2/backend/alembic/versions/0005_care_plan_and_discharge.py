"""0005 care plan, treatment and discharge tables.

Revision ID: 0005_care_plan_and_discharge
Revises: 0004_episodes_and_clinical
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    BillingMode,
    CarePlanStatus,
    CareSetting,
    DischargeOutcome,
    DischargeStatus,
    FollowupReminderChannel,
    FollowupStatus,
    GoalStatus,
    ProgressReviewDecision,
    ProgressReviewStatus,
    QuotationStatus,
    SessionStatus,
    enum_values,
)

revision = "0005_care_plan_and_discharge"
down_revision = "0004_episodes_and_clinical"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...], *, nullable: bool = False) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({quoted})"
    return f"({column} IS NULL OR {expr})" if nullable else expr


def upgrade() -> None:
    op.create_table(
        "care_plan",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(CarePlanStatus)), name=op.f("ck_care_plan_status_enum")),
        sa.ForeignKeyConstraint(["activated_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_activated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_care_plan_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_care_plan")),
        sa.UniqueConstraint("code", name=op.f("uq_care_plan_code")),
    )
    op.create_index(op.f("ix_care_plan_activated_by_staff_id"), "care_plan", ["activated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_care_plan_created_by_staff_id"), "care_plan", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_care_plan_episode_id"), "care_plan", ["episode_id"], unique=False)
    op.create_index(op.f("ix_care_plan_updated_by_staff_id"), "care_plan", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "care_plan_version",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("care_plan_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("care_setting", sa.Text(), nullable=False),
        sa.Column("sessions_total", sa.Integer(), nullable=False),
        sa.Column("sessions_per_week", sa.Integer(), nullable=False),
        sa.Column("expected_duration_weeks", sa.Integer(), nullable=False),
        sa.Column("goals_note", sa.Text(), nullable=True),
        sa.Column("proposed_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_mode", sa.Text(), nullable=True),
        sa.Column("package_id", sa.Integer(), nullable=True),
        sa.Column("unit_price_paise", sa.Integer(), nullable=True),
        sa.Column("discount_paise", sa.Integer(), nullable=False),
        sa.Column("discount_approved_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("supersedes_version_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("billing_mode", enum_values(BillingMode), nullable=True), name=op.f("ck_care_plan_version_billing_mode_enum")),
        sa.CheckConstraint(_in_list("care_setting", enum_values(CareSetting)), name=op.f("ck_care_plan_version_care_setting_enum")),
        sa.CheckConstraint("discount_paise >= 0", name=op.f("ck_care_plan_version_discount_paise_non_negative")),
        sa.CheckConstraint("expected_duration_weeks >= 0", name=op.f("ck_care_plan_version_expected_duration_weeks_non_negative")),
        sa.CheckConstraint("sessions_per_week >= 0", name=op.f("ck_care_plan_version_sessions_per_week_non_negative")),
        sa.CheckConstraint("sessions_total >= 0", name=op.f("ck_care_plan_version_sessions_total_non_negative")),
        sa.CheckConstraint("unit_price_paise IS NULL OR unit_price_paise >= 0", name=op.f("ck_care_plan_version_unit_price_paise_non_negative")),
        sa.CheckConstraint("version_no >= 1", name=op.f("ck_care_plan_version_version_no_positive")),
        sa.ForeignKeyConstraint(["care_plan_id"], ["care_plan.id"], name=op.f("fk_care_plan_version_care_plan_id_care_plan"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_version_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["discount_approved_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_version_discount_approved_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["package_id"], ["package.id"], name=op.f("fk_care_plan_version_package_id_package"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["proposed_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_version_proposed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supersedes_version_id"], ["care_plan_version.id"], name=op.f("fk_care_plan_version_supersedes_version_id_care_plan_version"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_care_plan_version_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_care_plan_version")),
        sa.UniqueConstraint("care_plan_id", "version_no", name="uq_care_plan_version_plan_ver"),
    )
    op.create_index(op.f("ix_care_plan_version_care_plan_id"), "care_plan_version", ["care_plan_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_created_by_staff_id"), "care_plan_version", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_discount_approved_by_staff_id"), "care_plan_version", ["discount_approved_by_staff_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_package_id"), "care_plan_version", ["package_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_proposed_by_staff_id"), "care_plan_version", ["proposed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_supersedes_version_id"), "care_plan_version", ["supersedes_version_id"], unique=False)
    op.create_index(op.f("ix_care_plan_version_updated_by_staff_id"), "care_plan_version", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_care_plan_version_current",
        "care_plan_version",
        ["care_plan_id"],
        unique=True,
        sqlite_where=sa.text("is_current = 1"),
        postgresql_where=sa.text("is_current IS TRUE"),
    )

    op.create_table(
        "quotation",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("care_plan_version_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_name", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(QuotationStatus)), name=op.f("ck_quotation_status_enum")),
        sa.CheckConstraint("total_paise >= 0", name=op.f("ck_quotation_total_paise_non_negative")),
        sa.ForeignKeyConstraint(["care_plan_version_id"], ["care_plan_version.id"], name=op.f("fk_quotation_care_plan_version_id_care_plan_version"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_quotation_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_quotation_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotation")),
        sa.UniqueConstraint("code", name=op.f("uq_quotation_code")),
    )
    op.create_index(op.f("ix_quotation_care_plan_version_id"), "quotation", ["care_plan_version_id"], unique=False)
    op.create_index(op.f("ix_quotation_created_by_staff_id"), "quotation", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_quotation_updated_by_staff_id"), "quotation", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "quotation_line",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("quotation_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("unit_price_paise", sa.Integer(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise >= 0", name=op.f("ck_quotation_line_amount_paise_non_negative")),
        sa.CheckConstraint("qty > 0", name=op.f("ck_quotation_line_qty_positive")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_quotation_line_tax_basis_points_non_negative")),
        sa.CheckConstraint("unit_price_paise >= 0", name=op.f("ck_quotation_line_unit_price_paise_non_negative")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_quotation_line_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["quotation_id"], ["quotation.id"], name=op.f("fk_quotation_line_quotation_id_quotation"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_quotation_line_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotation_line")),
    )
    op.create_index(op.f("ix_quotation_line_created_by_staff_id"), "quotation_line", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_quotation_line_quotation_id"), "quotation_line", ["quotation_id"], unique=False)
    op.create_index(op.f("ix_quotation_line_updated_by_staff_id"), "quotation_line", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "session",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("care_plan_id", sa.Integer(), nullable=True),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("session_no", sa.Integer(), nullable=False),
        sa.Column("therapist_staff_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("subjective", sa.Text(), nullable=True),
        sa.Column("pain_nprs", sa.Integer(), nullable=True),
        sa.Column("findings", sa.Text(), nullable=True),
        sa.Column("treatment_given", sa.Text(), nullable=True),
        sa.Column("plan_next", sa.Text(), nullable=True),
        sa.Column("travel_km", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at", name=op.f("ck_session_ended_after_started")),
        sa.CheckConstraint("pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)", name=op.f("ck_session_pain_nprs_range")),
        sa.CheckConstraint("session_no >= 1", name=op.f("ck_session_session_no_positive")),
        sa.CheckConstraint(_in_list("status", enum_values(SessionStatus)), name=op.f("ck_session_status_enum")),
        sa.CheckConstraint("travel_km IS NULL OR travel_km >= 0", name=op.f("ck_session_travel_km_non_negative")),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointment.id"], name=op.f("fk_session_appointment_id_appointment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["care_plan_id"], ["care_plan.id"], name=op.f("fk_session_care_plan_id_care_plan"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_session_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_session_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["signed_by_staff_id"], ["staff.id"], name=op.f("fk_session_signed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["therapist_staff_id"], ["staff.id"], name=op.f("fk_session_therapist_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_session_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session")),
        sa.UniqueConstraint("appointment_id", name=op.f("uq_session_appointment_id")),
        sa.UniqueConstraint("code", name=op.f("uq_session_code")),
    )
    op.create_index(op.f("ix_session_care_plan_id"), "session", ["care_plan_id"], unique=False)
    op.create_index(op.f("ix_session_created_by_staff_id"), "session", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_episode_id"), "session", ["episode_id"], unique=False)
    op.create_index(op.f("ix_session_signed_by_staff_id"), "session", ["signed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_therapist_staff_id"), "session", ["therapist_staff_id"], unique=False)
    op.create_index(op.f("ix_session_updated_by_staff_id"), "session", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "session_exercise",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("sets", sa.Integer(), nullable=True),
        sa.Column("reps", sa.Integer(), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("duration_minutes IS NULL OR duration_minutes > 0", name=op.f("ck_session_exercise_duration_positive")),
        sa.CheckConstraint("reps IS NULL OR reps > 0", name=op.f("ck_session_exercise_reps_positive")),
        sa.CheckConstraint("sets IS NULL OR sets > 0", name=op.f("ck_session_exercise_sets_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_session_exercise_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], name=op.f("fk_session_exercise_exercise_id_exercise"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], name=op.f("fk_session_exercise_session_id_session"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_session_exercise_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_exercise")),
    )
    op.create_index(op.f("ix_session_exercise_created_by_staff_id"), "session_exercise", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_exercise_exercise_id"), "session_exercise", ["exercise_id"], unique=False)
    op.create_index(op.f("ix_session_exercise_session_id"), "session_exercise", ["session_id"], unique=False)
    op.create_index(op.f("ix_session_exercise_updated_by_staff_id"), "session_exercise", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "session_supply",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("stock_movement_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty > 0", name=op.f("ck_session_supply_qty_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_session_supply_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_item.id"], name=op.f("fk_session_supply_item_id_inventory_item"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], name=op.f("fk_session_supply_session_id_session"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_session_supply_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_supply")),
    )
    op.create_index(op.f("ix_session_supply_created_by_staff_id"), "session_supply", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_supply_item_id"), "session_supply", ["item_id"], unique=False)
    op.create_index(op.f("ix_session_supply_session_id"), "session_supply", ["session_id"], unique=False)
    op.create_index(op.f("ix_session_supply_stock_movement_id"), "session_supply", ["stock_movement_id"], unique=False)
    op.create_index(op.f("ix_session_supply_updated_by_staff_id"), "session_supply", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "session_amendment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changes_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_session_amendment_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_session_amendment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], name=op.f("fk_session_amendment_session_id_session"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_amendment")),
    )
    op.create_index(op.f("ix_session_amendment_by_staff_id"), "session_amendment", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_amendment_created_by_staff_id"), "session_amendment", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_session_amendment_session_id"), "session_amendment", ["session_id"], unique=False)

    op.create_table(
        "progress_review",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("care_plan_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("reviewed_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("decision", enum_values(ProgressReviewDecision)), name=op.f("ck_progress_review_decision_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(ProgressReviewStatus)), name=op.f("ck_progress_review_status_enum")),
        sa.ForeignKeyConstraint(["care_plan_id"], ["care_plan.id"], name=op.f("fk_progress_review_care_plan_id_care_plan"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_progress_review_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_progress_review_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by_staff_id"], ["staff.id"], name=op.f("fk_progress_review_reviewed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_progress_review_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_progress_review")),
    )
    op.create_index(op.f("ix_progress_review_care_plan_id"), "progress_review", ["care_plan_id"], unique=False)
    op.create_index(op.f("ix_progress_review_created_by_staff_id"), "progress_review", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_progress_review_episode_id"), "progress_review", ["episode_id"], unique=False)
    op.create_index(op.f("ix_progress_review_reviewed_by_staff_id"), "progress_review", ["reviewed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_progress_review_updated_by_staff_id"), "progress_review", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "progress_review_goal",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("review_id", sa.Integer(), nullable=False),
        sa.Column("goal_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(GoalStatus)), name=op.f("ck_progress_review_goal_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_progress_review_goal_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["goal_id"], ["goal.id"], name=op.f("fk_progress_review_goal_goal_id_goal"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["review_id"], ["progress_review.id"], name=op.f("fk_progress_review_goal_review_id_progress_review"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_progress_review_goal_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_progress_review_goal")),
    )
    op.create_index(op.f("ix_progress_review_goal_created_by_staff_id"), "progress_review_goal", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_progress_review_goal_goal_id"), "progress_review_goal", ["goal_id"], unique=False)
    op.create_index(op.f("ix_progress_review_goal_review_id"), "progress_review_goal", ["review_id"], unique=False)
    op.create_index(op.f("ix_progress_review_goal_updated_by_staff_id"), "progress_review_goal", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "dues_waiver",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approved_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise >= 0", name=op.f("ck_dues_waiver_amount_paise_non_negative")),
        sa.CheckConstraint("length(trim(reason)) > 0", name=op.f("ck_dues_waiver_reason_non_empty")),
        sa.ForeignKeyConstraint(["approved_by_staff_id"], ["staff.id"], name=op.f("fk_dues_waiver_approved_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_dues_waiver_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_dues_waiver_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_dues_waiver_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dues_waiver")),
    )
    op.create_index(op.f("ix_dues_waiver_approved_by_staff_id"), "dues_waiver", ["approved_by_staff_id"], unique=False)
    op.create_index(op.f("ix_dues_waiver_created_by_staff_id"), "dues_waiver", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_dues_waiver_episode_id"), "dues_waiver", ["episode_id"], unique=False)
    op.create_index(op.f("ix_dues_waiver_updated_by_staff_id"), "dues_waiver", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "discharge",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("condition_at_discharge", sa.Text(), nullable=True),
        sa.Column("advice", sa.Text(), nullable=True),
        sa.Column("discharged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discharged_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("waiver_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("outcome", enum_values(DischargeOutcome)), name=op.f("ck_discharge_outcome_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(DischargeStatus)), name=op.f("ck_discharge_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_discharge_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["discharged_by_staff_id"], ["staff.id"], name=op.f("fk_discharge_discharged_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_discharge_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_discharge_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["waiver_id"], ["dues_waiver.id"], name=op.f("fk_discharge_waiver_id_dues_waiver"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discharge")),
        sa.UniqueConstraint("code", name=op.f("uq_discharge_code")),
        sa.UniqueConstraint("episode_id", name=op.f("uq_discharge_episode_id")),
    )
    op.create_index(op.f("ix_discharge_created_by_staff_id"), "discharge", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_discharge_discharged_by_staff_id"), "discharge", ["discharged_by_staff_id"], unique=False)
    op.create_index(op.f("ix_discharge_updated_by_staff_id"), "discharge", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_discharge_waiver_id"), "discharge", ["waiver_id"], unique=False)

    op.create_table(
        "discharge_exercise",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("discharge_id", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_discharge_exercise_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["discharge_id"], ["discharge.id"], name=op.f("fk_discharge_exercise_discharge_id_discharge"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], name=op.f("fk_discharge_exercise_exercise_id_exercise"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_discharge_exercise_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discharge_exercise")),
    )
    op.create_index(op.f("ix_discharge_exercise_created_by_staff_id"), "discharge_exercise", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_discharge_exercise_discharge_id"), "discharge_exercise", ["discharge_id"], unique=False)
    op.create_index(op.f("ix_discharge_exercise_exercise_id"), "discharge_exercise", ["exercise_id"], unique=False)
    op.create_index(op.f("ix_discharge_exercise_updated_by_staff_id"), "discharge_exercise", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "followup",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("discharge_id", sa.Integer(), nullable=True),
        sa.Column("check_label", sa.Text(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("outcome_notes", sa.Text(), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(FollowupStatus)), name=op.f("ck_followup_status_enum")),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointment.id"], name=op.f("fk_followup_appointment_id_appointment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_followup_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["discharge_id"], ["discharge.id"], name=op.f("fk_followup_discharge_id_discharge"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["done_by_staff_id"], ["staff.id"], name=op.f("fk_followup_done_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_followup_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_followup_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followup")),
    )
    op.create_index(op.f("ix_followup_appointment_id"), "followup", ["appointment_id"], unique=False)
    op.create_index(op.f("ix_followup_created_by_staff_id"), "followup", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_followup_discharge_id"), "followup", ["discharge_id"], unique=False)
    op.create_index(op.f("ix_followup_done_by_staff_id"), "followup", ["done_by_staff_id"], unique=False)
    op.create_index(op.f("ix_followup_episode_id"), "followup", ["episode_id"], unique=False)
    op.create_index(op.f("ix_followup_updated_by_staff_id"), "followup", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "followup_reminder",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("followup_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("channel", enum_values(FollowupReminderChannel)), name=op.f("ck_followup_reminder_channel_enum")),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_followup_reminder_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_followup_reminder_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["followup_id"], ["followup.id"], name=op.f("fk_followup_reminder_followup_id_followup"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followup_reminder")),
    )
    op.create_index(op.f("ix_followup_reminder_by_staff_id"), "followup_reminder", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_followup_reminder_created_by_staff_id"), "followup_reminder", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_followup_reminder_followup_id"), "followup_reminder", ["followup_id"], unique=False)

    with op.batch_alter_table("appointment") as batch_op:
        batch_op.create_foreign_key(
            "fk_appointment_care_plan_id_care_plan",
            "care_plan",
            ["care_plan_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_appointment_followup_id_followup",
            "followup",
            ["followup_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("appointment") as batch_op:
        batch_op.drop_constraint("fk_appointment_followup_id_followup", type_="foreignkey")
        batch_op.drop_constraint("fk_appointment_care_plan_id_care_plan", type_="foreignkey")

    op.drop_table("followup_reminder")
    op.drop_table("followup")
    op.drop_table("discharge_exercise")
    op.drop_table("discharge")
    op.drop_table("dues_waiver")
    op.drop_table("progress_review_goal")
    op.drop_table("progress_review")
    op.drop_table("session_amendment")
    op.drop_table("session_supply")
    op.drop_table("session_exercise")
    op.drop_table("session")
    op.drop_table("quotation_line")
    op.drop_table("quotation")
    op.drop_table("care_plan_version")
    op.drop_table("care_plan")
