"""Persistent domain tables. Money is stored in integer paise."""
from datetime import datetime, timezone, date
from uuid import uuid4
from sqlalchemy import String, Integer, BigInteger, Boolean, DateTime, Date, ForeignKey, JSON, CheckConstraint, Index, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def uid():
    return str(uuid4())


from .core.timezones import now_tz as now


class Base(DeclarativeBase):
    pass


class RoleDefinition(Base):
    __tablename__ = 'role_definitions'
    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), default='', server_default='')
    patient_scope: Mapped[str] = mapped_column(String(50), default='assigned', server_default='assigned')
    permissions: Mapped[dict] = mapped_column(JSON)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('false'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(500))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('false'))


class LoginSession(Base):
    __tablename__ = 'login_sessions'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    csrf: Mapped[str] = mapped_column(String(100))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttempt(Base):
    __tablename__ = 'login_attempts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    key: Mapped[str] = mapped_column(String(64), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Settings(Base):
    __tablename__ = 'centre_settings'
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    data: Mapped[dict] = mapped_column(JSON)


class Patient(Base):
    __tablename__ = 'patients'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    phone: Mapped[str] = mapped_column(String(30), index=True)
    data: Mapped[dict] = mapped_column(JSON)
    # Optional extended columns
    patient_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    aadhaar_number: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=True, index=True)
    status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(30), nullable=True)
    blood_group: Mapped[str | None] = mapped_column(String(10), nullable=True)
    payer_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    priority: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # Independent clinical lifecycle and workflow classification fields
    current_care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True, default='OP')
    recommended_care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True)
    clinical_stage: Mapped[str | None] = mapped_column(String(50), nullable=True)
    admission_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    care_plan_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    therapy_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    financial_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    followup_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    active_episode_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # P1 additive identity & revocable QR columns (nullable, no backfill yet)
    alt_id_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    alt_id_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    qr_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    qr_token_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        Index('uq_patients_patient_code', 'patient_code', unique=True, postgresql_where=text("patient_code IS NOT NULL AND patient_code != ''"), sqlite_where=text("patient_code IS NOT NULL AND patient_code != ''")),
        Index('uq_patients_qr_token', 'qr_token', unique=True, postgresql_where=text("qr_token IS NOT NULL AND qr_token != ''"), sqlite_where=text("qr_token IS NOT NULL AND qr_token != ''")),
    )


class RehabilitationEpisode(Base):
    __tablename__ = 'rehabilitation_episodes'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    episode_code: Mapped[str] = mapped_column(String(50), index=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    doctor: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    start_date: Mapped[str] = mapped_column(String(10), index=True)
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    workflow_stage: Mapped[str] = mapped_column(String(50), default='Awaiting Consultation', index=True)
    recommended_care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True, default='OPD')
    current_care_setting: Mapped[str] = mapped_column(String(50), default='OP', index=True)
    home_program_active: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False, server_default=text('false'))
    status: Mapped[str] = mapped_column(String(30), default='Active', index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        Index('uq_episodes_episode_code', 'episode_code', unique=True, postgresql_where=text("episode_code IS NOT NULL AND episode_code != ''"), sqlite_where=text("episode_code IS NOT NULL AND episode_code != ''")),
        Index('uq_episodes_one_active_per_patient', 'patient', unique=True, postgresql_where=text("status = 'Active'"), sqlite_where=text("status = 'Active'")),
        CheckConstraint("recommended_care_setting IS NULL OR recommended_care_setting IN ('OPD','IPD','Home')", name='chk_episodes_recommended_cs_canonical'),
    )


class Bed(Base):
    __tablename__ = 'beds'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    room: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default='Ready')
    __table_args__ = (CheckConstraint("status IN ('Ready','Cleaning')"),)


class Admission(Base):
    __tablename__ = 'admissions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    bed: Mapped[str] = mapped_column(ForeignKey('beds.id'))
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    care_plan_id: Mapped[str | None] = mapped_column(ForeignKey('care_plans.id'), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default='Active')
    admission_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    admitting_doctor: Mapped[str | None] = mapped_column(String(36), nullable=True)
    admit_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    discharge_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    daily_rate_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    expected_stay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        Index('one_active_patient_stay', 'patient', unique=True, postgresql_where=text("status = 'Active'"), sqlite_where=text("status = 'Active'")),
        Index('one_active_bed_stay', 'bed', unique=True, postgresql_where=text("status = 'Active'"), sqlite_where=text("status = 'Active'")),
        Index('uq_admissions_admission_code', 'admission_code', unique=True, postgresql_where=text("admission_code IS NOT NULL AND admission_code != ''"), sqlite_where=text("admission_code IS NOT NULL AND admission_code != ''")),
        CheckConstraint("status IN ('Active','Discharged')", name='chk_admissions_status'),
        CheckConstraint("discharge_date IS NULL OR admit_date IS NULL OR discharge_date >= admit_date", name='chk_admissions_discharge_date'),
    )


class ClinicalRecord:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON)


class Assessment(ClinicalRecord, Base):
    __tablename__ = 'assessments'
    assessment_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    status: Mapped[str | None] = mapped_column(String(50), nullable=True, default='Draft')
    diagnosis: Mapped[str | None] = mapped_column(String(500), nullable=True)
    care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True)
    recommended_care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True)
    signed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        Index('uq_assessments_assessment_code', 'assessment_code', unique=True, postgresql_where=text("assessment_code IS NOT NULL AND assessment_code != ''"), sqlite_where=text("assessment_code IS NOT NULL AND assessment_code != ''")),
        CheckConstraint("status IS NULL OR status IN ('Waiting','Draft','Pending review','Awaiting review','Signed','Returned')", name='chk_assessments_status'),
    )


class Plan(ClinicalRecord, Base):
    __tablename__ = 'care_plans'
    status: Mapped[str] = mapped_column(String(20), default='Active')
    plan_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    signed_assessment_id: Mapped[str | None] = mapped_column(ForeignKey('assessments.id'), nullable=True, index=True)
    care_pathway: Mapped[str | None] = mapped_column(String(50), nullable=True)
    diagnosis: Mapped[str | None] = mapped_column(String(500), nullable=True)
    care_setting: Mapped[str | None] = mapped_column(String(50), nullable=True)
    total_sessions: Mapped[int | None] = mapped_column(Integer, nullable=True, default=12)
    sessions_done: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    version: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    approved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_mode: Mapped[str | None] = mapped_column(String(20), nullable=True, default='per_session', server_default='per_session')
    quotation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    fee_per_session_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    discount_pct: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0, server_default='0')
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    __table_args__ = (
        Index('uq_care_plans_plan_code', 'plan_code', unique=True, postgresql_where=text("plan_code IS NOT NULL AND plan_code != ''"), sqlite_where=text("plan_code IS NOT NULL AND plan_code != ''")),
        Index('uq_care_plans_one_active_per_episode', 'episode_id', unique=True, postgresql_where=text("status = 'Active' AND episode_id IS NOT NULL"), sqlite_where=text("status = 'Active' AND episode_id IS NOT NULL")),
        CheckConstraint("status IN ('Draft','Active','Completed','Superseded','Discontinued')", name='chk_care_plans_status'),
        CheckConstraint("total_sessions IS NULL OR (total_sessions >= 1 AND total_sessions <= 100)", name='chk_care_plans_total_sessions'),
        CheckConstraint("billing_mode IS NULL OR billing_mode IN ('package','per_session')", name='chk_care_plans_billing_mode'),
        CheckConstraint("discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)", name='chk_care_plans_discount_pct'),
    )


class Appointment(Base):
    __tablename__ = 'appointments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    plan: Mapped[str | None] = mapped_column(ForeignKey('care_plans.id'), nullable=True, index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    appointment_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    therapist: Mapped[str] = mapped_column(ForeignKey('users.id'))
    date: Mapped[str] = mapped_column(String(10), index=True)
    time: Mapped[str] = mapped_column(String(5))
    duration: Mapped[int] = mapped_column(Integer)
    room: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default='Scheduled')
    # Explicit visit purpose. Only 'Initial assessment' appointments are reported as a confirmed
    # assessment in patient messages; legacy rows (NULL) are never inferred to be one.
    purpose: Mapped[str | None] = mapped_column(String(30), nullable=True)
    __table_args__ = (
        CheckConstraint('duration >= 15 AND duration <= 120'),
        CheckConstraint("status IN ('Scheduled','Booked','Arrived','In session','Completed','Cancelled','No-show')", name='chk_appointments_status'),
    )


class SessionNote(ClinicalRecord, Base):
    __tablename__ = 'session_notes'
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'), unique=True)
    session_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    pain_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    session_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str | None] = mapped_column(String(30), nullable=True, default='Completed')
    __table_args__ = (
        Index('uq_session_notes_session_code', 'session_code', unique=True, postgresql_where=text("session_code IS NOT NULL AND session_code != ''"), sqlite_where=text("session_code IS NOT NULL AND session_code != ''")),
        CheckConstraint("(pain_before IS NULL OR (pain_before >= 0 AND pain_before <= 10)) AND (pain_after IS NULL OR (pain_after >= 0 AND pain_after <= 10))", name='chk_session_notes_pain_range'),
    )


class Review(ClinicalRecord, Base):
    __tablename__ = 'progress_reviews'
    plan: Mapped[str] = mapped_column(ForeignKey('care_plans.id'))
    review_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    decision: Mapped[str | None] = mapped_column(String(50), nullable=True, default='Continue')
    functional_score: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Charge(Base):
    __tablename__ = 'charges'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    date: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(300))
    amount: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(100), unique=True)
    source_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (
        CheckConstraint('amount > 0'),
        Index('uq_charges_source_active', 'source_type', 'source_id', unique=True, postgresql_where=text("source_type IS NOT NULL AND source_id IS NOT NULL AND voided_at IS NULL"), sqlite_where=text("source_type IS NOT NULL AND source_id IS NOT NULL AND voided_at IS NULL")),
    )


class Payment(Base):
    __tablename__ = 'payments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    receipt_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[str] = mapped_column(String(30))
    reference: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (
        CheckConstraint('amount > 0'),
        CheckConstraint("method IN ('Cash','UPI','Card','Bank transfer','Insurance')", name='chk_payments_method'),
        Index('uq_payments_receipt_code', 'receipt_code', unique=True, postgresql_where=text("receipt_code IS NOT NULL AND receipt_code != ''"), sqlite_where=text("receipt_code IS NOT NULL AND receipt_code != ''")),
    )


class DayClose(Base):
    __tablename__ = 'day_closes'
    status: Mapped[str] = mapped_column(String(20), default='Closed', server_default='Closed')
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    date: Mapped[str] = mapped_column(String(10), unique=True)
    counted: Mapped[int] = mapped_column(BigInteger)
    expected: Mapped[int] = mapped_column(BigInteger)
    variance: Mapped[int] = mapped_column(BigInteger)
    notes: Mapped[str] = mapped_column(String(2000))
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))


class Audit(Base):
    __tablename__ = 'audit_events'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    actor: Mapped[str] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Command(Base):
    __tablename__ = 'idempotency_commands'
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('users.id'))
    digest: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)


class NoteSignoff(Base):
    __tablename__ = 'note_signoffs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    note: Mapped[str] = mapped_column(ForeignKey('session_notes.id'), unique=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    author_name: Mapped[str] = mapped_column(String(200))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    content_hash: Mapped[str] = mapped_column(String(64))


class NoteAmendment(Base):
    __tablename__ = 'note_amendments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    note: Mapped[str] = mapped_column(ForeignKey('session_notes.id'), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    author_name: Mapped[str] = mapped_column(String(200))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reason: Mapped[str] = mapped_column(String(5000))
    correction: Mapped[str] = mapped_column(String(5000))


class CloseReopening(Base):
    __tablename__ = 'close_reopenings'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    close: Mapped[str] = mapped_column(ForeignKey('day_closes.id'), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reason: Mapped[str] = mapped_column(String(5000))
    snapshot: Mapped[dict] = mapped_column(JSON)


class PatientAssignment(Base):
    __tablename__ = 'patient_assignments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    staff: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    role: Mapped[str] = mapped_column(String(30))
    start_date: Mapped[str] = mapped_column(String(10), index=True)
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    assigned_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class WardAssignment(Base):
    __tablename__ = 'ward_assignments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    staff: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    ward: Mapped[str] = mapped_column(String(100), index=True)
    start_date: Mapped[str] = mapped_column(String(10), index=True)
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    assigned_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NursingObservation(Base):
    __tablename__ = 'nursing_observations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON)


class NursingTask(Base):
    __tablename__ = 'nursing_tasks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    ward: Mapped[str] = mapped_column(String(100), index=True)
    description: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default='Pending')
    due_date: Mapped[str] = mapped_column(String(10), index=True)
    shift: Mapped[str] = mapped_column(String(20), default='Morning')
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    completed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(String(2000), default='')
    __table_args__ = (CheckConstraint("status IN ('Pending','Completed','Cancelled')"),)


class ShiftHandover(Base):
    __tablename__ = 'shift_handovers'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    ward: Mapped[str] = mapped_column(String(100), index=True)
    shift: Mapped[str] = mapped_column(String(20))
    date: Mapped[str] = mapped_column(String(10), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    summary: Mapped[str] = mapped_column(String(5000))
    patient_highlights: Mapped[dict] = mapped_column(JSON)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# --- NEW EXTENSIONS: Home Visits, Discharges, Invoices, Inventory ---

class HomeVisit(ClinicalRecord, Base):
    __tablename__ = 'home_visits'
    appointment_id: Mapped[str | None] = mapped_column(ForeignKey('appointments.id'), nullable=True, index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    care_plan_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    therapist: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    address: Mapped[str] = mapped_column(String(300))
    travel_time: Mapped[str] = mapped_column(String(50), default='30 mins')
    checkin_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    checkout_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='Scheduled')


class Discharge(ClinicalRecord, Base):
    __tablename__ = 'clinical_discharges'
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    discharge_type: Mapped[str | None] = mapped_column(String(50), nullable=True, default='Inpatient')
    care_plan_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    admission_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    discharge_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    reason: Mapped[str] = mapped_column(String(200), default='Goals Achieved')
    status: Mapped[str] = mapped_column(String(20), default='Finalized')
    admin_override: Mapped[bool] = mapped_column(Boolean, default=False)
    unpaid_balance_paise_snapshot: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    dues_acknowledged_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    __table_args__ = (
        Index('uq_discharges_discharge_code', 'discharge_code', unique=True, postgresql_where=text("discharge_code IS NOT NULL AND discharge_code != ''"), sqlite_where=text("discharge_code IS NOT NULL AND discharge_code != ''")),
        Index('uq_discharges_episode_id', 'episode_id', unique=True, postgresql_where=text("episode_id IS NOT NULL AND episode_id != ''"), sqlite_where=text("episode_id IS NOT NULL AND episode_id != ''")),
    )


class Invoice(Base):
    __tablename__ = 'invoices'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    invoice_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True)
    care_plan_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    quotation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    subtotal_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    discount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    insurance_cover_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    total: Mapped[int] = mapped_column(BigInteger, default=0)
    paid_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(20), default='Unpaid')
    insurance_claim_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    insurance_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        Index('uq_invoices_invoice_code', 'invoice_code', unique=True, postgresql_where=text("invoice_code IS NOT NULL AND invoice_code != ''"), sqlite_where=text("invoice_code IS NOT NULL AND invoice_code != ''")),
        CheckConstraint('total >= 0', name='chk_invoices_total_nonneg'),
        CheckConstraint("status IN ('Unpaid','Partial','Paid','Void')", name='chk_invoices_status'),
    )


class Quotation(Base):
    """Saved package cost estimate / quotation prior to care plan approval and invoicing."""
    __tablename__ = 'quotations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    quote_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey('rehabilitation_episodes.id'), nullable=True, index=True)
    care_plan_id: Mapped[str | None] = mapped_column(ForeignKey('care_plans.id'), nullable=True)
    sessions: Mapped[int] = mapped_column(Integer, default=12)
    rate_per_session_paise: Mapped[int] = mapped_column(BigInteger, default=80000)
    discount_pct: Mapped[int] = mapped_column(Integer, default=0)
    insurance_cover_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    net_total_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(20), default='Draft', index=True)
    valid_until: Mapped[str | None] = mapped_column(String(10), nullable=True)
    converted_invoice_id: Mapped[str | None] = mapped_column(ForeignKey('invoices.id'), nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        CheckConstraint("status IN ('Draft','Sent','Accepted','Expired')", name='chk_quotation_status'),
        CheckConstraint('discount_pct >= 0 AND discount_pct <= 100', name='chk_quotation_discount'),
    )


class InvoiceLine(Base):
    """Normalized line items belonging to an invoice."""
    __tablename__ = 'invoice_lines'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    invoice_id: Mapped[str] = mapped_column(ForeignKey('invoices.id', ondelete='CASCADE'), index=True)
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    line_total_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    source_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint('quantity >= 1', name='chk_inv_line_qty'),
        CheckConstraint('line_total_paise >= 0', name='chk_inv_line_total'),
    )


class PaymentAllocation(Base):
    """Explicit allocation linking a payment receipt to one or more invoices."""
    __tablename__ = 'payment_allocations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    payment_id: Mapped[str] = mapped_column(ForeignKey('payments.id', ondelete='CASCADE'), index=True)
    invoice_id: Mapped[str] = mapped_column(ForeignKey('invoices.id'), index=True)
    allocated_amount: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_payment_alloc_pair', 'payment_id', 'invoice_id', unique=True),
        CheckConstraint('allocated_amount > 0', name='chk_payment_alloc_positive'),
    )


class InventoryItem(Base):
    __tablename__ = 'inventory_items'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(50))  # 'Equipment' or 'Consumable'
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=5)
    unit_cost: Mapped[int] = mapped_column(BigInteger, default=0)
    supplier: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_service: Mapped[str | None] = mapped_column(String(10), nullable=True)
    next_service_due: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default='In stock')
    data: Mapped[dict] = mapped_column(JSON)


class UsageLog(Base):
    __tablename__ = 'inventory_usage_logs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    item_id: Mapped[str] = mapped_column(ForeignKey('inventory_items.id'), index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    patient_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON)


class Exercise(Base):
    __tablename__ = 'exercises'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    body_area: Mapped[str] = mapped_column(String(100), index=True)
    instructions: Mapped[str] = mapped_column(String(2000), default='')
    media_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    default_sets: Mapped[int] = mapped_column(Integer, default=3)
    default_reps: Mapped[str] = mapped_column(String(50), default='10-12')
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class EpisodeMeasure(Base):
    """A measure confirmed by a clinician for one patient's care episode (care plan).
    Measure, version, unit, region, side, movement and method are fixed for the
    lifetime of the row, so all of its observations are comparable."""
    __tablename__ = 'episode_measures'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    plan: Mapped[str] = mapped_column(ForeignKey('care_plans.id'), index=True)
    measure_id: Mapped[str] = mapped_column(String(50))
    measure_version: Mapped[str] = mapped_column(String(20))
    unit: Mapped[str] = mapped_column(String(20))
    body_region: Mapped[str] = mapped_column(String(50), default='')
    side: Mapped[str] = mapped_column(String(20), default='')
    movement: Mapped[str] = mapped_column(String(100), default='')
    method: Mapped[str] = mapped_column(String(100), default='')
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    target_value: Mapped[float | None] = mapped_column(nullable=True)
    target_note: Mapped[str] = mapped_column(String(500), default='')
    status: Mapped[str] = mapped_column(String(20), default='Active')
    baseline_observation: Mapped[str | None] = mapped_column(String(36), nullable=True)
    confirmed_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    retired_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_reason: Mapped[str] = mapped_column(String(500), default='')
    __table_args__ = (CheckConstraint("status IN ('Active','Retired')", name='episode_measure_status'),)


class MeasureObservation(Base):
    """One recorded result (or documented absence of a result) for a tracked measure.
    Amendments add a new row and point the old one at it via superseded_by."""
    __tablename__ = 'measure_observations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    plan: Mapped[str] = mapped_column(ForeignKey('care_plans.id'), index=True)
    episode_measure: Mapped[str] = mapped_column(ForeignKey('episode_measures.id'), index=True)
    measure_id: Mapped[str] = mapped_column(String(50))
    measure_version: Mapped[str] = mapped_column(String(20))
    unit: Mapped[str] = mapped_column(String(20))
    value: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(30), default='Recorded')
    reason: Mapped[str] = mapped_column(String(500), default='')
    recorded_on: Mapped[str] = mapped_column(String(10), index=True)
    recorded_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    source_type: Mapped[str] = mapped_column(String(20))
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    review: Mapped[str | None] = mapped_column(ForeignKey('progress_reviews.id'), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(String(2000), default='')
    superseded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    amendment_reason: Mapped[str] = mapped_column(String(1000), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Recorded','Not recorded','Not applicable','Unable to assess','Declined')", name='measure_observation_status'),
        CheckConstraint("source_type IN ('assessment','review','manual')", name='measure_observation_source'),
    )



class MessagingPermission(Base):
    """Append-only record of WhatsApp messaging permission for one recipient of one patient.
    The latest row for (patient, recipient_type, phone) is the current state."""
    __tablename__ = 'messaging_permissions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    clinic: Mapped[str] = mapped_column(String(50), default='default', index=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    channel: Mapped[str] = mapped_column(String(20), default='whatsapp')
    recipient_type: Mapped[str] = mapped_column(String(20))          # patient | caregiver
    recipient_name: Mapped[str] = mapped_column(String(200), default='')
    relationship: Mapped[str] = mapped_column(String(100), default='')
    phone: Mapped[str] = mapped_column(String(20))                   # E.164, e.g. +919876543210
    status: Mapped[str] = mapped_column(String(20))                  # granted | declined | revoked
    source: Mapped[str] = mapped_column(String(100))
    note: Mapped[str] = mapped_column(String(500), default='')
    recorded_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)   # NULL = patient STOP reply
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("recipient_type IN ('patient','caregiver')", name='msg_perm_recipient'),
        CheckConstraint("status IN ('granted','declined','revoked')", name='msg_perm_status'),
    )


class Notification(Base):
    """One outbound WhatsApp message. Status only moves forward from provider evidence."""
    __tablename__ = 'notifications'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    clinic: Mapped[str] = mapped_column(String(50), default='default', index=True)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    appointment: Mapped[str | None] = mapped_column(ForeignKey('appointments.id'), nullable=True)
    channel: Mapped[str] = mapped_column(String(20), default='whatsapp')
    message_type: Mapped[str] = mapped_column(String(50))
    template_key: Mapped[str] = mapped_column(String(50))
    template_name: Mapped[str] = mapped_column(String(100))
    template_language: Mapped[str] = mapped_column(String(20))
    template_version: Mapped[str] = mapped_column(String(20))
    recipient_type: Mapped[str] = mapped_column(String(20))
    recipient_name: Mapped[str] = mapped_column(String(200), default='')
    relationship: Mapped[str] = mapped_column(String(100), default='')
    recipient_phone: Mapped[str] = mapped_column(String(20))
    params: Mapped[list] = mapped_column(JSON)                       # ordered template parameters
    preview_text: Mapped[str] = mapped_column(String(2000))
    snapshot: Mapped[dict] = mapped_column(JSON)                     # facts used, re-checked before dispatch
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(30), default='Queued', index=True)
    provider_status: Mapped[str] = mapped_column(String(50), default='')
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_error: Mapped[str] = mapped_column(String(1000), default='')
    cancel_reason: Mapped[str] = mapped_column(String(500), default='')
    triggered_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list] = mapped_column(JSON, default=list)        # [{at, event, detail}]
    __table_args__ = (
        CheckConstraint("status IN ('Queued','Sending','Submitted','Sent','Delivered','Read','Failed','Unknown','Cancelled')",
                        name='notification_status'),
    )


class WhatsAppWebhookEvent(Base):
    """Processed webhook events, for de-duplication of provider retries."""
    __tablename__ = 'whatsapp_webhook_events'
    event_key: Mapped[str] = mapped_column(String(200), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))                    # status | inbound
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    payload: Mapped[dict] = mapped_column(JSON)


# =============================================================================
# HRMS (Human Resource Management System) Domain Tables
# =============================================================================

class HrmsEmployee(Base):
    """Unified employee profile shared across Attendance, Scheduling, Payroll, Performance & Training."""
    __tablename__ = 'hrms_employees'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    emp_code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True, unique=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    email: Mapped[str] = mapped_column(String(200), default='')
    phone: Mapped[str] = mapped_column(String(30), default='')
    department: Mapped[str] = mapped_column(String(100), index=True)
    designation: Mapped[str] = mapped_column(String(150), default='')
    employment_type: Mapped[str] = mapped_column(String(50), default='Full-time')
    join_date: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(30), default='Active')
    weekly_off: Mapped[str] = mapped_column(String(50), default='Sunday')
    basic_salary: Mapped[int] = mapped_column(BigInteger, default=0)        # paise
    allowances: Mapped[int] = mapped_column(BigInteger, default=0)          # paise
    default_deductions: Mapped[int] = mapped_column(BigInteger, default=0)  # paise
    salary_components: Mapped[dict] = mapped_column(JSON, default=dict)
    documents: Mapped[list] = mapped_column(JSON, default=list)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Active','On Leave','Inactive')", name='hrms_emp_status'),
    )


class HrmsAttendance(Base):
    """Daily employee attendance, check-in/out timestamps and server-calculated working minutes."""
    __tablename__ = 'hrms_attendance'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    status: Mapped[str] = mapped_column(String(20), default='Present')
    shift_name: Mapped[str] = mapped_column(String(80), default='')
    in_time: Mapped[str] = mapped_column(String(10), default='')
    out_time: Mapped[str] = mapped_column(String(10), default='')
    work_minutes: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(String(500), default='')
    marked_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_hrms_attendance_emp_date', 'employee_id', 'date', unique=True),
        CheckConstraint("status IN ('Present','Absent','Late','On Leave','Half Day')", name='hrms_att_status'),
    )


class HrmsLeaveRequest(Base):
    """Employee leave applications and approval workflow integrated with Attendance & Shifts."""
    __tablename__ = 'hrms_leave_requests'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    leave_type: Mapped[str] = mapped_column(String(50), default='Casual Leave')
    start_date: Mapped[str] = mapped_column(String(10), index=True)
    end_date: Mapped[str] = mapped_column(String(10), index=True)
    days: Mapped[int] = mapped_column(Integer, default=1)
    reason: Mapped[str] = mapped_column(String(1000), default='')
    status: Mapped[str] = mapped_column(String(20), default='Pending')
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str] = mapped_column(String(500), default='')
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Pending','Approved','Rejected','Cancelled')", name='hrms_leave_status'),
    )


class HrmsShift(Base):
    """Employee duty shifts & weekly off roster (distinct from patient therapy appointments)."""
    __tablename__ = 'hrms_shifts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    shift_code: Mapped[str] = mapped_column(String(20), default='A')
    shift_label: Mapped[str] = mapped_column(String(80), default='A (9 AM - 5 PM)')
    start_time: Mapped[str] = mapped_column(String(10), default='09:00')
    end_time: Mapped[str] = mapped_column(String(10), default='17:00')
    department: Mapped[str] = mapped_column(String(100), default='')
    duty_area: Mapped[str] = mapped_column(String(100), default='')
    status: Mapped[str] = mapped_column(String(30), default='Scheduled')
    notes: Mapped[str] = mapped_column(String(500), default='')
    assigned_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_hrms_shift_emp_date', 'employee_id', 'date', unique=True),
        CheckConstraint("status IN ('Scheduled','On Leave','Off','Completed','Cancelled')", name='hrms_shift_status'),
    )


class HrmsPayroll(Base):
    """Monthly employee payroll calculations (INR paise), configurable deductions & payslips."""
    __tablename__ = 'hrms_payroll'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    working_days: Mapped[int] = mapped_column(Integer, default=26)
    present_days: Mapped[int] = mapped_column(Integer, default=0)
    leave_days: Mapped[int] = mapped_column(Integer, default=0)
    absent_days: Mapped[int] = mapped_column(Integer, default=0)
    late_days: Mapped[int] = mapped_column(Integer, default=0)
    basic_salary: Mapped[int] = mapped_column(BigInteger, default=0)
    allowances: Mapped[int] = mapped_column(BigInteger, default=0)
    gross_salary: Mapped[int] = mapped_column(BigInteger, default=0)
    attendance_deduction: Mapped[int] = mapped_column(BigInteger, default=0)
    deductions: Mapped[int] = mapped_column(BigInteger, default=0)
    net_salary: Mapped[int] = mapped_column(BigInteger, default=0)
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default='Pending')
    processed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(String(500), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_hrms_payroll_emp_month', 'employee_id', 'month', unique=True),
        CheckConstraint("status IN ('Pending','Processed','On Hold')", name='hrms_payroll_status'),
    )


class HrmsPerformance(Base):
    """Employee goals, appraisals, ratings and manager feedback."""
    __tablename__ = 'hrms_performance'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    review_period: Mapped[str] = mapped_column(String(50), index=True)
    goal_title: Mapped[str] = mapped_column(String(300), default='')
    goal_status: Mapped[str] = mapped_column(String(30), default='In Progress')
    rating: Mapped[int] = mapped_column(Integer, default=0)  # Stored as rating * 10 (e.g., 45 = 4.5 stars)
    status: Mapped[str] = mapped_column(String(30), default='In Progress')
    outcome_band: Mapped[str] = mapped_column(String(50), default='In Progress')
    goals: Mapped[list] = mapped_column(JSON, default=list)
    feedback: Mapped[str] = mapped_column(String(3000), default='')
    appraisal_note: Mapped[str] = mapped_column(String(2000), default='')
    reviewer_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('In Progress','Completed')", name='hrms_perf_status'),
    )


class HrmsTraining(Base):
    """Basic employee training records, certifications and expiry tracking."""
    __tablename__ = 'hrms_training'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey('hrms_employees.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(200), default='')
    category: Mapped[str] = mapped_column(String(50), default='Certification')
    training_date: Mapped[str] = mapped_column(String(10))
    expiry_date: Mapped[str] = mapped_column(String(10), default='')
    status: Mapped[str] = mapped_column(String(30), default='Completed')
    notes: Mapped[str] = mapped_column(String(500), default='')
    recorded_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Scheduled','Completed','Expired')", name='hrms_train_status'),
    )


# ===========================================================================
# BASIC IN-HOUSE PHARMACY MODULE
# ===========================================================================

class PharmacyMedicine(Base):
    """In-house pharmacy medicine inventory master."""
    __tablename__ = 'pharmacy_medicines'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(50), default='Tablet')  # Tablet, Capsule, Syrup, Injection, Ointment, Other
    batch_number: Mapped[str] = mapped_column(String(100), default='', index=True)
    expiry_date: Mapped[str] = mapped_column(String(10), default='', index=True)  # YYYY-MM-DD
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    purchase_price: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    selling_price: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=10)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        Index('uq_pharmacy_medicines_name_batch_ci', func.lower(func.trim(name)), func.lower(func.trim(batch_number)), unique=True),
    )


class PharmacySupplier(Base):
    """Medicine vendor/supplier directory."""
    __tablename__ = 'pharmacy_suppliers'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    phone: Mapped[str] = mapped_column(String(50), default='')
    address: Mapped[str] = mapped_column(String(300), default='')
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_pharmacy_suppliers_name_ci', func.lower(func.trim(name)), unique=True),
    )


class PharmacyPurchase(Base):
    """Stock replenishment / inward purchase entry."""
    __tablename__ = 'pharmacy_purchases'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    purchase_number: Mapped[str] = mapped_column(String(50), default='', index=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey('pharmacy_suppliers.id'), index=True)
    supplier_name: Mapped[str] = mapped_column(String(200), default='')
    medicine_id: Mapped[str] = mapped_column(ForeignKey('pharmacy_medicines.id'), index=True)
    medicine_name: Mapped[str] = mapped_column(String(200), default='')
    batch_number: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    purchase_price: Mapped[int] = mapped_column(BigInteger, default=0)  # unit cost in paise
    total_amount: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    expiry_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    purchase_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    status: Mapped[str] = mapped_column(String(20), default='Received')  # 'Received', 'Ordered'
    recorded_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    recorded_by_name: Mapped[str] = mapped_column(String(200), default='')
    notes: Mapped[str] = mapped_column(String(300), default='')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index('uq_pharmacy_purchases_number', 'purchase_number', unique=True, postgresql_where=text("purchase_number IS NOT NULL AND purchase_number != ''"), sqlite_where=text("purchase_number IS NOT NULL AND purchase_number != ''")),
    )


class PharmacyPrescription(Base):
    """Clinical prescriptions fetched and managed for pharmacy dispensing."""
    __tablename__ = 'pharmacy_prescriptions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    patient_name: Mapped[str] = mapped_column(String(200), default='')
    patient_code: Mapped[str] = mapped_column(String(50), default='')
    doctor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    doctor_name: Mapped[str] = mapped_column(String(200), default='')
    date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    medicines: Mapped[list] = mapped_column(JSON, default=list)  # list of { medicine_name, dosage, frequency, quantity, instructions }
    status: Mapped[str] = mapped_column(String(20), default='Pending')  # 'Pending', 'Partially Dispensed', 'Dispensed', 'Cancelled'
    dispensed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispensed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    dispensed_by_name: Mapped[str] = mapped_column(String(200), default='')
    sale_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str] = mapped_column(String(500), default='')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Pending','Partially Dispensed','Dispensed','Cancelled')", name='pharmacy_rx_status'),
    )


class PharmacySale(Base):
    """Direct pharmacy point-of-sale bill and medicine issuance."""
    __tablename__ = 'pharmacy_sales'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    bill_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey('patients.id'), nullable=True, index=True)
    customer_type: Mapped[str] = mapped_column(String(20), default='Patient')  # 'Patient', 'Walk-in'
    customer_name: Mapped[str] = mapped_column(String(200))
    customer_phone: Mapped[str] = mapped_column(String(50), default='')
    prescription_id: Mapped[str | None] = mapped_column(ForeignKey('pharmacy_prescriptions.id'), nullable=True)
    payment_method: Mapped[str] = mapped_column(String(20), default='Cash')  # 'Cash', 'UPI', 'Card'
    subtotal: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    discount: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    total_amount: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    amount_paid: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    balance_due: Mapped[int] = mapped_column(BigInteger, default=0)  # in paise
    payment_status: Mapped[str] = mapped_column(String(20), default='Paid')  # 'Paid', 'Partially Paid', 'Due'
    status: Mapped[str] = mapped_column(String(20), default='Paid')  # 'Paid', 'Refunded'
    sold_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    sold_by_name: Mapped[str] = mapped_column(String(200), default='')
    sale_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    items: Mapped[list] = mapped_column(JSON, default=list)  # list of { medicine_id, medicine_name, batch_number, quantity, unit_price, total_price }
    notes: Mapped[str] = mapped_column(String(500), default='')
    charge_id: Mapped[str | None] = mapped_column(ForeignKey('charges.id'), nullable=True)
    payment_id: Mapped[str | None] = mapped_column(ForeignKey('payments.id'), nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# =============================================================================
# Lab & Diagnostics Domain Tables (External Referral Architecture)
# =============================================================================

class DiagnosticTestCatalogue(Base):
    """Master catalogue of diagnostic tests ordered and referred externally."""
    __tablename__ = 'diagnostic_test_catalogue'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(80), index=True, default='Blood Tests')
    sample_type: Mapped[str] = mapped_column(String(80), default='')
    fasting_required: Mapped[bool] = mapped_column(Boolean, default=False)
    turnaround_hours: Mapped[int] = mapped_column(Integer, default=24)
    estimated_cost: Mapped[int] = mapped_column(BigInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ExternalDiagnosticCentre(Base):
    """External partner diagnostic centres and reference labs for investigations."""
    __tablename__ = 'external_diagnostic_centres'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    centre_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    contact_number: Mapped[str] = mapped_column(String(50), default='')
    email: Mapped[str] = mapped_column(String(100), default='')
    address: Mapped[str] = mapped_column(String(300), default='')
    contact_person: Mapped[str] = mapped_column(String(100), default='')
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(String(500), default='')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DiagnosticTestRequest(Base):
    """Clinical request for diagnostic tests/investigations prescribed by hospital doctors."""
    __tablename__ = 'diagnostic_test_requests'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    request_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    patient_name: Mapped[str] = mapped_column(String(200), default='')
    patient_code: Mapped[str] = mapped_column(String(50), default='')
    encounter_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    category: Mapped[str] = mapped_column(String(80), default='Blood Tests')
    priority: Mapped[str] = mapped_column(String(30), default='Routine')
    clinical_reason: Mapped[str] = mapped_column(String(1000), default='')
    special_instructions: Mapped[str] = mapped_column(String(1000), default='')
    requested_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    requested_by_name: Mapped[str] = mapped_column(String(200), default='')
    request_date: Mapped[str] = mapped_column(String(10), index=True)
    status: Mapped[str] = mapped_column(String(30), default='Requested')
    cancellation_reason: Mapped[str] = mapped_column(String(500), default='')
    items: Mapped[list] = mapped_column(JSON, default=list)
    referral_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    report_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Requested','Referred','Report Received','Completed','Cancelled')", name='diag_req_status'),
    )


class ExternalLabReferral(Base):
    """External referral order issued to partner diagnostic centre with referral slip tracking."""
    __tablename__ = 'external_lab_referrals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    referral_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    request_id: Mapped[str] = mapped_column(ForeignKey('diagnostic_test_requests.id'), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    patient_name: Mapped[str] = mapped_column(String(200), default='')
    patient_code: Mapped[str] = mapped_column(String(50), default='')
    external_lab_id: Mapped[str] = mapped_column(ForeignKey('external_diagnostic_centres.id'), index=True)
    external_lab_name: Mapped[str] = mapped_column(String(200), default='')
    referral_date: Mapped[str] = mapped_column(String(10), index=True)
    priority: Mapped[str] = mapped_column(String(30), default='Routine')
    sample_collection_mode: Mapped[str] = mapped_column(String(50), default='Centre Walk-in')
    status: Mapped[str] = mapped_column(String(30), default='Sent')
    tests_referred: Mapped[list] = mapped_column(JSON, default=list)
    referral_notes: Mapped[str] = mapped_column(String(1000), default='')
    referred_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    referred_by_name: Mapped[str] = mapped_column(String(200), default='')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Sent','Report Received','Completed','Cancelled')", name='diag_ref_status'),
    )


class DiagnosticReport(Base):
    """Diagnostic investigation report received from external lab, clinical review & findings archive."""
    __tablename__ = 'diagnostic_reports'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    report_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    referral_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    patient_name: Mapped[str] = mapped_column(String(200), default='')
    patient_code: Mapped[str] = mapped_column(String(50), default='')
    test_name: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(80), default='Blood Tests', index=True)
    external_lab_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    external_lab_name: Mapped[str] = mapped_column(String(200), default='')
    report_date: Mapped[str] = mapped_column(String(10), index=True)
    file_url: Mapped[str] = mapped_column(String(5000), default='')
    file_name: Mapped[str] = mapped_column(String(250), default='')
    file_size: Mapped[int] = mapped_column(BigInteger, default=0)
    file_type: Mapped[str] = mapped_column(String(50), default='')
    findings_summary: Mapped[str] = mapped_column(String(3000), default='')
    impression: Mapped[str] = mapped_column(String(1500), default='')
    is_abnormal: Mapped[bool] = mapped_column(Boolean, default=False)
    parameters: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default='Pending Review')
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_by_name: Mapped[str] = mapped_column(String(200), default='')
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clinical_notes: Mapped[str] = mapped_column(String(2000), default='')
    follow_up_recommendation: Mapped[str] = mapped_column(String(1000), default='')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('Pending Review','Reviewed & Completed')", name='diag_rpt_status'),
    )


