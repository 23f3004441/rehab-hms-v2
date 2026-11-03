"""Persistent domain tables. Money is stored in integer paise."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import String, Integer, BigInteger, Boolean, DateTime, ForeignKey, JSON, CheckConstraint, Index, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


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
    status: Mapped[str] = mapped_column(String(20), default='Active')
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        Index('one_active_patient_stay', 'patient', unique=True, postgresql_where=text("status = 'Active'"), sqlite_where=text("status = 'Active'")),
        Index('one_active_bed_stay', 'bed', unique=True, postgresql_where=text("status = 'Active'"), sqlite_where=text("status = 'Active'")),
    )


class ClinicalRecord:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON)


class Assessment(ClinicalRecord, Base):
    __tablename__ = 'assessments'


class Plan(ClinicalRecord, Base):
    __tablename__ = 'care_plans'
    status: Mapped[str] = mapped_column(String(20), default='Active')


class Appointment(Base):
    __tablename__ = 'appointments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    plan: Mapped[str] = mapped_column(ForeignKey('care_plans.id'))
    therapist: Mapped[str] = mapped_column(ForeignKey('users.id'))
    date: Mapped[str] = mapped_column(String(10), index=True)
    time: Mapped[str] = mapped_column(String(5))
    duration: Mapped[int] = mapped_column(Integer)
    room: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default='Scheduled')
    __table_args__ = (CheckConstraint('duration >= 15 AND duration <= 120'),)


class SessionNote(ClinicalRecord, Base):
    __tablename__ = 'session_notes'
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'), unique=True)


class Review(ClinicalRecord, Base):
    __tablename__ = 'progress_reviews'
    plan: Mapped[str] = mapped_column(ForeignKey('care_plans.id'))


class Charge(Base):
    __tablename__ = 'charges'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    date: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(300))
    amount: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(100), unique=True)
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (CheckConstraint('amount > 0'),)


class Payment(Base):
    __tablename__ = 'payments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    patient: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[str] = mapped_column(String(30))
    reference: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (CheckConstraint('amount > 0'),)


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
