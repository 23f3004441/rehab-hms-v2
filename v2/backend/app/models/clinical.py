"""Domain 3D: Episodes & Clinical SQLAlchemy models (15 tables)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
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

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, utc_now
from app.models.enums import (
    AdmissionAdviceStatus,
    AppointmentKind,
    AppointmentLocation,
    AppointmentStatus,
    AssessmentFindingKind,
    AssessmentStatus,
    BodySide,
    ConsentGivenBy,
    EpisodeClinicianRole,
    EpisodeEventType,
    EpisodeMeasureStatus,
    EpisodeStatus,
    GoalStatus,
    MeasureReadingSource,
    ObservationStatus,
    ReferralStatus,
    enum_check,
)


class Episode(FullAuditMixin, Base):
    __tablename__ = "episode"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=EpisodeStatus.OPEN.value)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", EpisodeStatus),
        CheckConstraint("episode_no >= 1", name="episode_no_positive"),
        UniqueConstraint("patient_id", "episode_no", name="uq_episode_patient_id_episode_no"),
    )


class EpisodeEvent(CreatedAuditMixin, Base):
    __tablename__ = "episode_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    event: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("event", EpisodeEventType),)


class EpisodeClinician(FullAuditMixin, Base):
    __tablename__ = "episode_clinician"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    from_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    to_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        enum_check("role", EpisodeClinicianRole),
        CheckConstraint("to_at IS NULL OR to_at >= from_at", name="to_at_after_from_at"),
    )


class Consent(FullAuditMixin, Base):
    __tablename__ = "consent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    given_by: Mapped[str] = mapped_column(Text, nullable=False)
    signer_name: Mapped[str] = mapped_column(Text, nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    recorded_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (enum_check("given_by", ConsentGivenBy),)


class Appointment(FullAuditMixin, Base):
    __tablename__ = "appointment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=AppointmentStatus.BOOKED.value)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_in_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    care_plan_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("care_plan.id", ondelete="RESTRICT", use_alter=True, name="fk_appointment_care_plan_id_care_plan"),
        nullable=True,
        index=True,
    )
    plan_session_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    followup_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("followup.id", ondelete="RESTRICT", use_alter=True, name="fk_appointment_followup_id_followup"),
        nullable=True,
        index=True,
    )
    series_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reschedule_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (
        enum_check("kind", AppointmentKind),
        enum_check("location", AppointmentLocation),
        enum_check("status", AppointmentStatus),
        CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
        CheckConstraint(
            "ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at",
            name="ended_after_started",
        ),
        CheckConstraint("reschedule_count >= 0", name="reschedule_count_non_negative"),
        Index("ix_appointment_staff_starts_at", "staff_id", "starts_at"),
        Index("ix_appointment_patient_starts_at", "patient_id", "starts_at"),
        Index(
            "uq_appointment_active_staff_slot",
            "staff_id",
            "starts_at",
            unique=True,
            sqlite_where=text("status IN ('booked', 'arrived', 'in_progress')"),
            postgresql_where=text("status IN ('booked', 'arrived', 'in_progress')"),
        ),
    )


class Vitals(FullAuditMixin, Base):
    __tablename__ = "vitals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    appointment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("appointment.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    admission_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("admission.id", ondelete="RESTRICT", use_alter=True, name="fk_vitals_admission_id_admission"),
        nullable=True,
        index=True,
    )
    taken_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    taken_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    bp_sys: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bp_dia: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pulse: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spo2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temp_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    resp_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    pain_nprs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("bp_sys IS NULL OR (bp_sys BETWEEN 30 AND 300)", name="bp_sys_plausible"),
        CheckConstraint("bp_dia IS NULL OR (bp_dia BETWEEN 20 AND 200)", name="bp_dia_plausible"),
        CheckConstraint("pulse IS NULL OR (pulse BETWEEN 20 AND 250)", name="pulse_plausible"),
        CheckConstraint("spo2 IS NULL OR (spo2 BETWEEN 40 AND 100)", name="spo2_plausible"),
        CheckConstraint("temp_c IS NULL OR (temp_c BETWEEN 30.0 AND 45.0)", name="temp_c_plausible"),
        CheckConstraint("resp_rate IS NULL OR (resp_rate BETWEEN 4 AND 80)", name="resp_rate_plausible"),
        CheckConstraint("weight_kg IS NULL OR (weight_kg > 0 AND weight_kg <= 400)", name="weight_kg_plausible"),
        CheckConstraint("pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)", name="pain_nprs_plausible"),
    )


class Assessment(FullAuditMixin, Base):
    __tablename__ = "assessment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("appointment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    clinician_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=AssessmentStatus.DRAFT.value)
    complaint: Mapped[str | None] = mapped_column(Text, nullable=True)
    history: Mapped[str | None] = mapped_column(Text, nullable=True)
    red_flags: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagnosis_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("diagnosis.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    diagnosis_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", AssessmentStatus),
        Index(
            "uq_assessment_signed_per_appointment",
            "appointment_id",
            unique=True,
            sqlite_where=text("status = 'signed'"),
            postgresql_where=text("status = 'signed'"),
        ),
    )


class AssessmentFinding(FullAuditMixin, Base):
    __tablename__ = "assessment_finding"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    body_part: Mapped[str | None] = mapped_column(Text, nullable=True)
    side: Mapped[str] = mapped_column(Text, nullable=False, default=BodySide.NA.value)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("kind", AssessmentFindingKind),
        enum_check("side", BodySide),
    )


class AssessmentAmendment(CreatedAuditMixin, Base):
    __tablename__ = "assessment_amendment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changes_json: Mapped[Any] = mapped_column(JSON, nullable=False)


class EpisodeMeasure(FullAuditMixin, Base):
    __tablename__ = "episode_measure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    measure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outcome_measure.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    baseline_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    baseline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=EpisodeMeasureStatus.ACTIVE.value)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (enum_check("status", EpisodeMeasureStatus),)


class MeasureReading(CreatedAuditMixin, Base):
    __tablename__ = "measure_reading"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_measure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode_measure.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    taken_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    observation_status: Mapped[str] = mapped_column(
        Text, nullable=False, default=ObservationStatus.RECORDED.value, server_default=ObservationStatus.RECORDED.value
    )
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_region: Mapped[str | None] = mapped_column(Text, nullable=True)
    side: Mapped[str | None] = mapped_column(Text, nullable=True)
    movement: Mapped[str | None] = mapped_column(Text, nullable=True)
    method: Mapped[str | None] = mapped_column(Text, nullable=True)
    measure_version: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("source", MeasureReadingSource),
        enum_check("observation_status", ObservationStatus),
        enum_check("side", BodySide, nullable=True),
        CheckConstraint(
            "(observation_status = 'recorded' AND value IS NOT NULL) "
            "OR (observation_status <> 'recorded' AND value IS NULL)",
            name="value_matches_observation_status",
        ),
        CheckConstraint(
            "observation_status NOT IN ('unable_to_assess', 'declined') "
            "OR (status_reason IS NOT NULL AND length(trim(status_reason)) >= 10)",
            name="status_reason_required",
        ),
    )


class MeasureSuggestionDismissal(CreatedAuditMixin, Base):
    __tablename__ = "measure_suggestion_dismissal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    measure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outcome_measure.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("episode_id", "measure_id", name="uq_measure_suggestion_dismissal_pair"),
    )


class Goal(FullAuditMixin, Base):
    __tablename__ = "goal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    target_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    episode_measure_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode_measure.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=GoalStatus.OPEN.value)
    status_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (enum_check("status", GoalStatus),)


class Referral(FullAuditMixin, Base):
    __tablename__ = "referral"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    to_name: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ReferralStatus.OPEN.value)
    referred_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (enum_check("status", ReferralStatus),)


class AdmissionAdvice(FullAuditMixin, Base):
    __tablename__ = "admission_advice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    advised_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    advised_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    ward_type_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=AdmissionAdviceStatus.ADVISED.value)
    admission_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "admission.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_admission_advice_admission_id_admission",
        ),
        nullable=True,
        index=True,
    )

    __table_args__ = (enum_check("status", AdmissionAdviceStatus),)
