"""0004 episodes and clinical tables.

Revision ID: 0004_episodes_and_clinical
Revises: 0003_patients
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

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
    ReferralStatus,
    enum_values,
)

revision = "0004_episodes_and_clinical"
down_revision = "0003_patients"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "episode",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("episode_no >= 1", name=op.f("ck_episode_episode_no_positive")),
        sa.CheckConstraint(_in_list("status", enum_values(EpisodeStatus)), name=op.f("ck_episode_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_episode_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_episode_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_episode_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_episode_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episode")),
        sa.UniqueConstraint("code", name=op.f("uq_episode_code")),
        sa.UniqueConstraint("patient_id", "episode_no", name="uq_episode_patient_id_episode_no"),
    )
    op.create_index(op.f("ix_episode_branch_id"), "episode", ["branch_id"], unique=False)
    op.create_index(op.f("ix_episode_created_by_staff_id"), "episode", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_episode_patient_id"), "episode", ["patient_id"], unique=False)
    op.create_index(op.f("ix_episode_updated_by_staff_id"), "episode", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "episode_event",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("event", enum_values(EpisodeEventType)), name=op.f("ck_episode_event_event_enum")),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_episode_event_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_episode_event_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_episode_event_episode_id_episode"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episode_event")),
    )
    op.create_index(op.f("ix_episode_event_by_staff_id"), "episode_event", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_episode_event_created_by_staff_id"), "episode_event", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_episode_event_episode_id"), "episode_event", ["episode_id"], unique=False)

    op.create_table(
        "episode_clinician",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("from_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("to_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("role", enum_values(EpisodeClinicianRole)), name=op.f("ck_episode_clinician_role_enum")),
        sa.CheckConstraint("to_at IS NULL OR to_at >= from_at", name=op.f("ck_episode_clinician_to_at_after_from_at")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_episode_clinician_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_episode_clinician_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_episode_clinician_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_episode_clinician_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episode_clinician")),
    )
    op.create_index(op.f("ix_episode_clinician_created_by_staff_id"), "episode_clinician", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_episode_clinician_episode_id"), "episode_clinician", ["episode_id"], unique=False)
    op.create_index(op.f("ix_episode_clinician_staff_id"), "episode_clinician", ["staff_id"], unique=False)
    op.create_index(op.f("ix_episode_clinician_updated_by_staff_id"), "episode_clinician", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "consent",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("given_by", sa.Text(), nullable=False),
        sa.Column("signer_name", sa.Text(), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("recorded_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("given_by", enum_values(ConsentGivenBy)), name=op.f("ck_consent_given_by_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_consent_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["document.id"], name=op.f("fk_consent_document_id_document"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_consent_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by_staff_id"], ["staff.id"], name=op.f("fk_consent_recorded_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_consent_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent")),
    )
    op.create_index(op.f("ix_consent_created_by_staff_id"), "consent", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_consent_document_id"), "consent", ["document_id"], unique=False)
    op.create_index(op.f("ix_consent_episode_id"), "consent", ["episode_id"], unique=False)
    op.create_index(op.f("ix_consent_recorded_by_staff_id"), "consent", ["recorded_by_staff_id"], unique=False)
    op.create_index(op.f("ix_consent_updated_by_staff_id"), "consent", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "appointment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("care_plan_id", sa.Integer(), nullable=True),
        sa.Column("plan_session_no", sa.Integer(), nullable=True),
        sa.Column("followup_id", sa.Integer(), nullable=True),
        sa.Column("series_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_appointment_ends_after_starts")),
        sa.CheckConstraint(_in_list("kind", enum_values(AppointmentKind)), name=op.f("ck_appointment_kind_enum")),
        sa.CheckConstraint(_in_list("location", enum_values(AppointmentLocation)), name=op.f("ck_appointment_location_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(AppointmentStatus)), name=op.f("ck_appointment_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_appointment_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["checked_in_by_staff_id"], ["staff.id"], name=op.f("fk_appointment_checked_in_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_appointment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_appointment_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_appointment_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_appointment_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_appointment_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointment")),
        sa.UniqueConstraint("code", name=op.f("uq_appointment_code")),
    )
    op.create_index(op.f("ix_appointment_branch_id"), "appointment", ["branch_id"], unique=False)
    op.create_index(op.f("ix_appointment_care_plan_id"), "appointment", ["care_plan_id"], unique=False)
    op.create_index(op.f("ix_appointment_checked_in_by_staff_id"), "appointment", ["checked_in_by_staff_id"], unique=False)
    op.create_index(op.f("ix_appointment_created_by_staff_id"), "appointment", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_appointment_episode_id"), "appointment", ["episode_id"], unique=False)
    op.create_index(op.f("ix_appointment_followup_id"), "appointment", ["followup_id"], unique=False)
    op.create_index(op.f("ix_appointment_patient_id"), "appointment", ["patient_id"], unique=False)
    op.create_index("ix_appointment_patient_starts_at", "appointment", ["patient_id", "starts_at"], unique=False)
    op.create_index(op.f("ix_appointment_staff_id"), "appointment", ["staff_id"], unique=False)
    op.create_index("ix_appointment_staff_starts_at", "appointment", ["staff_id", "starts_at"], unique=False)
    op.create_index(op.f("ix_appointment_updated_by_staff_id"), "appointment", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_appointment_active_staff_slot",
        "appointment",
        ["staff_id", "starts_at"],
        unique=True,
        sqlite_where=sa.text("status IN ('booked', 'arrived', 'in_progress')"),
        postgresql_where=sa.text("status IN ('booked', 'arrived', 'in_progress')"),
    )

    op.create_table(
        "vitals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("admission_id", sa.Integer(), nullable=True),
        sa.Column("taken_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("taken_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("bp_sys", sa.Integer(), nullable=True),
        sa.Column("bp_dia", sa.Integer(), nullable=True),
        sa.Column("pulse", sa.Integer(), nullable=True),
        sa.Column("spo2", sa.Integer(), nullable=True),
        sa.Column("temp_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("resp_rate", sa.Integer(), nullable=True),
        sa.Column("weight_kg", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("pain_nprs", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("bp_dia IS NULL OR (bp_dia BETWEEN 20 AND 200)", name=op.f("ck_vitals_bp_dia_plausible")),
        sa.CheckConstraint("bp_sys IS NULL OR (bp_sys BETWEEN 30 AND 300)", name=op.f("ck_vitals_bp_sys_plausible")),
        sa.CheckConstraint("pain_nprs IS NULL OR (pain_nprs BETWEEN 0 AND 10)", name=op.f("ck_vitals_pain_nprs_plausible")),
        sa.CheckConstraint("pulse IS NULL OR (pulse BETWEEN 20 AND 250)", name=op.f("ck_vitals_pulse_plausible")),
        sa.CheckConstraint("resp_rate IS NULL OR (resp_rate BETWEEN 4 AND 80)", name=op.f("ck_vitals_resp_rate_plausible")),
        sa.CheckConstraint("spo2 IS NULL OR (spo2 BETWEEN 40 AND 100)", name=op.f("ck_vitals_spo2_plausible")),
        sa.CheckConstraint("temp_c IS NULL OR (temp_c BETWEEN 30.0 AND 45.0)", name=op.f("ck_vitals_temp_c_plausible")),
        sa.CheckConstraint("weight_kg IS NULL OR (weight_kg > 0 AND weight_kg <= 400)", name=op.f("ck_vitals_weight_kg_plausible")),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointment.id"], name=op.f("fk_vitals_appointment_id_appointment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_vitals_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_vitals_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_vitals_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["taken_by_staff_id"], ["staff.id"], name=op.f("fk_vitals_taken_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_vitals_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vitals")),
    )
    op.create_index(op.f("ix_vitals_admission_id"), "vitals", ["admission_id"], unique=False)
    op.create_index(op.f("ix_vitals_appointment_id"), "vitals", ["appointment_id"], unique=False)
    op.create_index(op.f("ix_vitals_created_by_staff_id"), "vitals", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_vitals_episode_id"), "vitals", ["episode_id"], unique=False)
    op.create_index(op.f("ix_vitals_patient_id"), "vitals", ["patient_id"], unique=False)
    op.create_index(op.f("ix_vitals_taken_by_staff_id"), "vitals", ["taken_by_staff_id"], unique=False)
    op.create_index(op.f("ix_vitals_updated_by_staff_id"), "vitals", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "assessment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("clinician_staff_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("complaint", sa.Text(), nullable=True),
        sa.Column("history", sa.Text(), nullable=True),
        sa.Column("red_flags", sa.Text(), nullable=True),
        sa.Column("diagnosis_id", sa.Integer(), nullable=True),
        sa.Column("diagnosis_text", sa.Text(), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(AssessmentStatus)), name=op.f("ck_assessment_status_enum")),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointment.id"], name=op.f("fk_assessment_appointment_id_appointment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["clinician_staff_id"], ["staff.id"], name=op.f("fk_assessment_clinician_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["diagnosis_id"], ["diagnosis.id"], name=op.f("fk_assessment_diagnosis_id_diagnosis"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_assessment_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["signed_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_signed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessment")),
        sa.UniqueConstraint("code", name=op.f("uq_assessment_code")),
    )
    op.create_index(op.f("ix_assessment_appointment_id"), "assessment", ["appointment_id"], unique=False)
    op.create_index(op.f("ix_assessment_clinician_staff_id"), "assessment", ["clinician_staff_id"], unique=False)
    op.create_index(op.f("ix_assessment_created_by_staff_id"), "assessment", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_assessment_diagnosis_id"), "assessment", ["diagnosis_id"], unique=False)
    op.create_index(op.f("ix_assessment_episode_id"), "assessment", ["episode_id"], unique=False)
    op.create_index(op.f("ix_assessment_signed_by_staff_id"), "assessment", ["signed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_assessment_updated_by_staff_id"), "assessment", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_assessment_signed_per_appointment",
        "assessment",
        ["appointment_id"],
        unique=True,
        sqlite_where=sa.text("status = 'signed'"),
        postgresql_where=sa.text("status = 'signed'"),
    )

    op.create_table(
        "assessment_finding",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("body_part", sa.Text(), nullable=True),
        sa.Column("side", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("kind", enum_values(AssessmentFindingKind)), name=op.f("ck_assessment_finding_kind_enum")),
        sa.CheckConstraint(_in_list("side", enum_values(BodySide)), name=op.f("ck_assessment_finding_side_enum")),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessment.id"], name=op.f("fk_assessment_finding_assessment_id_assessment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_finding_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_finding_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessment_finding")),
    )
    op.create_index(op.f("ix_assessment_finding_assessment_id"), "assessment_finding", ["assessment_id"], unique=False)
    op.create_index(op.f("ix_assessment_finding_created_by_staff_id"), "assessment_finding", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_assessment_finding_updated_by_staff_id"), "assessment_finding", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "assessment_amendment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changes_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessment.id"], name=op.f("fk_assessment_amendment_assessment_id_assessment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_assessment_amendment_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_assessment_amendment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessment_amendment")),
    )
    op.create_index(op.f("ix_assessment_amendment_assessment_id"), "assessment_amendment", ["assessment_id"], unique=False)
    op.create_index(op.f("ix_assessment_amendment_by_staff_id"), "assessment_amendment", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_assessment_amendment_created_by_staff_id"), "assessment_amendment", ["created_by_staff_id"], unique=False)

    op.create_table(
        "episode_measure",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("measure_id", sa.Integer(), nullable=False),
        sa.Column("baseline_value", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("baseline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target_value", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(EpisodeMeasureStatus)), name=op.f("ck_episode_measure_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_episode_measure_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_episode_measure_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["measure_id"], ["outcome_measure.id"], name=op.f("fk_episode_measure_measure_id_outcome_measure"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_episode_measure_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episode_measure")),
    )
    op.create_index(op.f("ix_episode_measure_created_by_staff_id"), "episode_measure", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_episode_measure_episode_id"), "episode_measure", ["episode_id"], unique=False)
    op.create_index(op.f("ix_episode_measure_measure_id"), "episode_measure", ["measure_id"], unique=False)
    op.create_index(op.f("ix_episode_measure_updated_by_staff_id"), "episode_measure", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "measure_reading",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_measure_id", sa.Integer(), nullable=False),
        sa.Column("value", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("taken_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("source", enum_values(MeasureReadingSource)), name=op.f("ck_measure_reading_source_enum")),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_measure_reading_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_measure_reading_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_measure_id"], ["episode_measure.id"], name=op.f("fk_measure_reading_episode_measure_id_episode_measure"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_measure_reading")),
    )
    op.create_index(op.f("ix_measure_reading_by_staff_id"), "measure_reading", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_measure_reading_created_by_staff_id"), "measure_reading", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_measure_reading_episode_measure_id"), "measure_reading", ["episode_measure_id"], unique=False)

    op.create_table(
        "measure_suggestion_dismissal",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("measure_id", sa.Integer(), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_measure_suggestion_dismissal_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_measure_suggestion_dismissal_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_measure_suggestion_dismissal_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["measure_id"], ["outcome_measure.id"], name=op.f("fk_measure_suggestion_dismissal_measure_id_outcome_measure"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_measure_suggestion_dismissal")),
        sa.UniqueConstraint("episode_id", "measure_id", name="uq_measure_suggestion_dismissal_pair"),
    )
    op.create_index(op.f("ix_measure_suggestion_dismissal_by_staff_id"), "measure_suggestion_dismissal", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_measure_suggestion_dismissal_created_by_staff_id"), "measure_suggestion_dismissal", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_measure_suggestion_dismissal_episode_id"), "measure_suggestion_dismissal", ["episode_id"], unique=False)
    op.create_index(op.f("ix_measure_suggestion_dismissal_measure_id"), "measure_suggestion_dismissal", ["measure_id"], unique=False)

    op.create_table(
        "goal",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("target_text", sa.Text(), nullable=True),
        sa.Column("episode_measure_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("status_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(GoalStatus)), name=op.f("ck_goal_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_goal_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_goal_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_measure_id"], ["episode_measure.id"], name=op.f("fk_goal_episode_measure_id_episode_measure"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_goal_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goal")),
    )
    op.create_index(op.f("ix_goal_created_by_staff_id"), "goal", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_goal_episode_id"), "goal", ["episode_id"], unique=False)
    op.create_index(op.f("ix_goal_episode_measure_id"), "goal", ["episode_measure_id"], unique=False)
    op.create_index(op.f("ix_goal_updated_by_staff_id"), "goal", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "referral",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("to_name", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("referred_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(ReferralStatus)), name=op.f("ck_referral_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_referral_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_referral_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["referred_by_staff_id"], ["staff.id"], name=op.f("fk_referral_referred_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_referral_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_referral")),
    )
    op.create_index(op.f("ix_referral_created_by_staff_id"), "referral", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_referral_episode_id"), "referral", ["episode_id"], unique=False)
    op.create_index(op.f("ix_referral_referred_by_staff_id"), "referral", ["referred_by_staff_id"], unique=False)
    op.create_index(op.f("ix_referral_updated_by_staff_id"), "referral", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "admission_advice",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("advised_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("advised_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("ward_type_value", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("admission_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(AdmissionAdviceStatus)), name=op.f("ck_admission_advice_status_enum")),
        sa.ForeignKeyConstraint(["advised_by_staff_id"], ["staff.id"], name=op.f("fk_admission_advice_advised_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_admission_advice_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_admission_advice_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_admission_advice_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admission_advice")),
    )
    op.create_index(op.f("ix_admission_advice_admission_id"), "admission_advice", ["admission_id"], unique=False)
    op.create_index(op.f("ix_admission_advice_advised_by_staff_id"), "admission_advice", ["advised_by_staff_id"], unique=False)
    op.create_index(op.f("ix_admission_advice_created_by_staff_id"), "admission_advice", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_admission_advice_episode_id"), "admission_advice", ["episode_id"], unique=False)
    op.create_index(op.f("ix_admission_advice_updated_by_staff_id"), "admission_advice", ["updated_by_staff_id"], unique=False)

    with op.batch_alter_table("audit_log") as batch_op:
        batch_op.create_foreign_key(
            "fk_audit_log_episode_id_episode",
            "episode",
            ["episode_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("document") as batch_op:
        batch_op.create_foreign_key(
            "fk_document_episode_id_episode",
            "episode",
            ["episode_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("document") as batch_op:
        batch_op.drop_constraint("fk_document_episode_id_episode", type_="foreignkey")

    with op.batch_alter_table("audit_log") as batch_op:
        batch_op.drop_constraint("fk_audit_log_episode_id_episode", type_="foreignkey")

    op.drop_table("admission_advice")
    op.drop_table("referral")
    op.drop_table("goal")
    op.drop_table("measure_suggestion_dismissal")
    op.drop_table("measure_reading")
    op.drop_table("episode_measure")
    op.drop_table("assessment_amendment")
    op.drop_table("assessment_finding")
    op.drop_table("assessment")
    op.drop_table("vitals")
    op.drop_table("appointment")
    op.drop_table("consent")
    op.drop_table("episode_clinician")
    op.drop_table("episode_event")
    op.drop_table("episode")
