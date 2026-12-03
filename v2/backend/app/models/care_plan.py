"""Domain 3E: Care Plan, Treatment & Discharge SQLAlchemy models (15 tables)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, non_negative_paise_check, utc_now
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
    enum_check,
)


class CarePlan(FullAuditMixin, Base):
    __tablename__ = "care_plan"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=CarePlanStatus.DRAFT.value)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("status", CarePlanStatus),)


class CarePlanVersion(FullAuditMixin, Base):
    __tablename__ = "care_plan_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    care_plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("care_plan.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    care_setting: Mapped[str] = mapped_column(Text, nullable=False)
    sessions_total: Mapped[int] = mapped_column(Integer, nullable=False)
    sessions_per_week: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_duration_weeks: Mapped[int] = mapped_column(Integer, nullable=False)
    goals_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    proposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    billing_mode: Mapped[str | None] = mapped_column(Text, nullable=True)
    package_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("package.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    unit_price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discount_approved_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("care_plan_version.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("care_setting", CareSetting),
        enum_check("billing_mode", BillingMode, nullable=True),
        CheckConstraint("version_no >= 1", name="version_no_positive"),
        CheckConstraint("sessions_total >= 0", name="sessions_total_non_negative"),
        CheckConstraint("sessions_per_week >= 0", name="sessions_per_week_non_negative"),
        CheckConstraint("expected_duration_weeks >= 0", name="expected_duration_weeks_non_negative"),
        CheckConstraint("unit_price_paise IS NULL OR unit_price_paise >= 0", name="unit_price_paise_non_negative"),
        non_negative_paise_check("discount_paise"),
        UniqueConstraint("care_plan_id", "version_no", name="uq_care_plan_version_plan_ver"),
        Index(
            "uq_care_plan_version_current",
            "care_plan_id",
            unique=True,
            sqlite_where=text("is_current = 1"),
            postgresql_where=text("is_current IS TRUE"),
        ),
    )


class Quotation(FullAuditMixin, Base):
    __tablename__ = "quotation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    care_plan_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("care_plan_version.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=QuotationStatus.DRAFT.value)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by_name: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", QuotationStatus),
        non_negative_paise_check("total_paise"),
    )


class QuotationLine(FullAuditMixin, Base):
    __tablename__ = "quotation_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quotation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("quotation.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint("qty > 0", name="qty_positive"),
        non_negative_paise_check("unit_price_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        non_negative_paise_check("amount_paise"),
    )


class SessionRecord(FullAuditMixin, Base):
    __tablename__ = "session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    appointment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("appointment.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    care_plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("care_plan.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    session_no: Mapped[int] = mapped_column(Integer, nullable=False)
    therapist_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=SessionStatus.DRAFT.value)
    subjective: Mapped[str | None] = mapped_column(Text, nullable=True)
    pain_nprs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    findings: Mapped[str | None] = mapped_column(Text, nullable=True)
    treatment_given: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_next: Mapped[str | None] = mapped_column(Text, nullable=True)
    travel_km: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", SessionStatus),
        CheckConstraint("session_no >= 1", name="session_no_positive"),
        CheckConstraint("ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at", name="ended_after_started"),
        CheckConstraint("pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)", name="pain_nprs_range"),
        CheckConstraint("travel_km IS NULL OR travel_km >= 0", name="travel_km_non_negative"),
    )


class SessionExercise(FullAuditMixin, Base):
    __tablename__ = "session_exercise"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("session.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    exercise_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("exercise.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("sets IS NULL OR sets > 0", name="sets_positive"),
        CheckConstraint("reps IS NULL OR reps > 0", name="reps_positive"),
        CheckConstraint("duration_minutes IS NULL OR duration_minutes > 0", name="duration_positive"),
    )


class SessionSupply(FullAuditMixin, Base):
    __tablename__ = "session_supply"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("session.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("inventory_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_movement_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "stock_movement.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_session_supply_stock_movement_id_stock_movement",
        ),
        nullable=True,
        index=True,
    )

    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)


class SessionAmendment(CreatedAuditMixin, Base):
    __tablename__ = "session_amendment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("session.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changes_json: Mapped[Any] = mapped_column(JSON, nullable=False)


class ProgressReview(FullAuditMixin, Base):
    __tablename__ = "progress_review"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    care_plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("care_plan.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    reviewed_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ProgressReviewStatus.DRAFT.value)

    __table_args__ = (
        enum_check("decision", ProgressReviewDecision),
        enum_check("status", ProgressReviewStatus),
    )


class ProgressReviewGoal(FullAuditMixin, Base):
    __tablename__ = "progress_review_goal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("progress_review.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    goal_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("goal.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (enum_check("status", GoalStatus),)


class DuesWaiver(FullAuditMixin, Base):
    __tablename__ = "dues_waiver"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (
        non_negative_paise_check("amount_paise"),
        CheckConstraint("length(trim(reason)) > 0", name="reason_non_empty"),
    )


class Discharge(FullAuditMixin, Base):
    __tablename__ = "discharge"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=DischargeStatus.DRAFT.value)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    condition_at_discharge: Mapped[str | None] = mapped_column(Text, nullable=True)
    advice: Mapped[str | None] = mapped_column(Text, nullable=True)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discharged_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    waiver_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("dues_waiver.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", DischargeStatus),
        enum_check("outcome", DischargeOutcome),
    )


class DischargeExercise(FullAuditMixin, Base):
    __tablename__ = "discharge_exercise"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    discharge_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discharge.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    exercise_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("exercise.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)


class Followup(FullAuditMixin, Base):
    __tablename__ = "followup"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    discharge_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("discharge.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    check_label: Mapped[str] = mapped_column(Text, nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=FollowupStatus.DUE.value)
    appointment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("appointment.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    outcome_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    done_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (enum_check("status", FollowupStatus),)


class FollowupReminder(CreatedAuditMixin, Base):
    __tablename__ = "followup_reminder"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    followup_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("followup.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(Text, nullable=False, default=FollowupReminderChannel.MANUAL.value)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("channel", FollowupReminderChannel),)
