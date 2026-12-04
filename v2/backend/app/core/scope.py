"""Row-level patient visibility scope helper for all clinical and module queries."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, exists, false, or_, select, true

from app.core.config import BREAK_GLASS_MINUTES, utc_now
from app.core.permissions import LEVEL_RANK, CurrentUser
from app.models.care_plan import SessionRecord
from app.models.clinical import Appointment, Episode, EpisodeClinician, Vitals
from app.models.enums import AdmissionStatus, AppointmentKind, AppointmentStatus, EpisodeClinicianRole
from app.models.foundation import AuditLog
from app.models.inpatient import Admission, Bed, BedAssignment, StaffWard
from app.models.patients import Patient


def _doctor_scope(staff_id: int, now: datetime) -> ColumnElement[bool]:
    clinician_clause = exists(
        select(EpisodeClinician.id)
        .join(Episode, Episode.id == EpisodeClinician.episode_id)
        .where(
            Episode.patient_id == Patient.id,
            EpisodeClinician.staff_id == staff_id,
            EpisodeClinician.role.in_(
                (
                    EpisodeClinicianRole.ASSESSING_DOCTOR.value,
                    EpisodeClinicianRole.OWNER_DOCTOR.value,
                )
            ),
            EpisodeClinician.from_at <= now,
            or_(EpisodeClinician.to_at.is_(None), EpisodeClinician.to_at > now),
        )
    )
    appt_clause = exists(
        select(Appointment.id).where(
            Appointment.patient_id == Patient.id,
            Appointment.staff_id == staff_id,
            Appointment.kind.in_(
                (
                    AppointmentKind.ASSESSMENT.value,
                    AppointmentKind.RECONSULTATION.value,
                    AppointmentKind.FOLLOW_UP.value,
                )
            ),
            Appointment.status.in_(
                (
                    AppointmentStatus.BOOKED.value,
                    AppointmentStatus.ARRIVED.value,
                    AppointmentStatus.COMPLETED.value,
                )
            ),
        )
    )
    return or_(clinician_clause, appt_clause)


def _therapist_scope(staff_id: int, now: datetime) -> ColumnElement[bool]:
    appt_clause = exists(
        select(Appointment.id).where(
            Appointment.patient_id == Patient.id,
            Appointment.staff_id == staff_id,
            Appointment.kind == AppointmentKind.SESSION.value,
        )
    )
    session_clause = exists(
        select(SessionRecord.id)
        .join(Episode, Episode.id == SessionRecord.episode_id)
        .where(
            Episode.patient_id == Patient.id,
            SessionRecord.therapist_staff_id == staff_id,
        )
    )
    clinician_clause = exists(
        select(EpisodeClinician.id)
        .join(Episode, Episode.id == EpisodeClinician.episode_id)
        .where(
            Episode.patient_id == Patient.id,
            EpisodeClinician.staff_id == staff_id,
            EpisodeClinician.role == EpisodeClinicianRole.TREATING_THERAPIST.value,
            EpisodeClinician.from_at <= now,
            or_(EpisodeClinician.to_at.is_(None), EpisodeClinician.to_at > now),
        )
    )
    return or_(appt_clause, session_clause, clinician_clause)


def _nurse_scope(staff_id: int, branch_tz: str) -> ColumnElement[bool]:
    tz = ZoneInfo(branch_tz)
    local_today = utc_now().astimezone(tz).date()
    day_start_utc = datetime.combine(local_today, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = (datetime.combine(local_today, time.min, tzinfo=tz) + timedelta(days=1)).astimezone(timezone.utc)
    ward_admission_clause = exists(
        select(Admission.id)
        .join(BedAssignment, BedAssignment.admission_id == Admission.id)
        .join(Bed, Bed.id == BedAssignment.bed_id)
        .join(StaffWard, StaffWard.ward_id == Bed.ward_id)
        .where(
            Admission.patient_id == Patient.id,
            Admission.status == AdmissionStatus.ACTIVE.value,
            BedAssignment.to_at.is_(None),
            StaffWard.staff_id == staff_id,
            StaffWard.from_date <= local_today,
            or_(StaffWard.to_date.is_(None), StaffWard.to_date >= local_today),
        )
    )
    vitals_appt_clause = exists(
        select(Appointment.id).where(
            Appointment.patient_id == Patient.id,
            Appointment.staff_id == staff_id,
        )
    )
    vitals_recorded_clause = exists(
        select(Vitals.id).where(
            Vitals.patient_id == Patient.id,
            Vitals.taken_by_staff_id == staff_id,
        )
    )
    arrived_today_clause = exists(
        select(Appointment.id).where(
            Appointment.patient_id == Patient.id,
            Appointment.status == AppointmentStatus.ARRIVED.value,
            Appointment.starts_at >= day_start_utc,
            Appointment.starts_at < day_end_utc,
        )
    )
    return or_(ward_admission_clause, vitals_appt_clause, vitals_recorded_clause, arrived_today_clause)


def visible_patient_filter(user: CurrentUser) -> ColumnElement[bool]:
    """Return a SQLAlchemy WHERE clause restricting Patient queries to what `user` may view."""
    if user.is_admin or user.has_scope("patients.see_all"):
        return true()

    now = utc_now()
    clauses: list[ColumnElement[bool]] = []

    for grant in user.roles:
        rname = grant.role_name
        perms = grant.permissions
        if rname == "Doctor" or (
            LEVEL_RANK.get(perms.get("careplan.clinical", "none"), 0) >= LEVEL_RANK["edit"]
            and LEVEL_RANK.get(perms.get("progress_discharge", "none"), 0) >= LEVEL_RANK["edit"]
        ):
            clauses.append(_doctor_scope(user.staff_id, now))
        elif rname == "Therapist" or (
            LEVEL_RANK.get(perms.get("sessions", "none"), 0) >= LEVEL_RANK["edit"]
        ):
            clauses.append(_therapist_scope(user.staff_id, now))
        elif rname == "Nurse" or (
            LEVEL_RANK.get(perms.get("inpatient.ward", "none"), 0) >= LEVEL_RANK["edit"]
            or LEVEL_RANK.get(perms.get("vitals.record", "none"), 0) >= LEVEL_RANK["edit"]
        ):
            clauses.append(_nurse_scope(user.staff_id, user.branch_timezone))
        elif rname in {"Pharmacist", "Lab technician"} or (
            LEVEL_RANK.get(perms.get("patients.list", "none"), 0) < LEVEL_RANK["view"]
        ):
            # Pharmacist, Lab technician, and non-patient roles get no directory patient list.
            continue
        elif LEVEL_RANK.get(perms.get("patients.list", "none"), 0) >= LEVEL_RANK["view"]:
            # Reception-style role with patients.list and none of the narrower scopes.
            return true()

    if user.has_scope("patients.break_glass"):
        cutoff = now - timedelta(minutes=BREAK_GLASS_MINUTES)
        clauses.append(
            exists(
                select(AuditLog.id).where(
                    AuditLog.action == "break_glass",
                    AuditLog.staff_id == user.staff_id,
                    AuditLog.patient_id == Patient.id,
                    AuditLog.at >= cutoff,
                )
            )
        )

    if not clauses:
        return false()
    return or_(*clauses)
