"""Shared read-only patient summary service reused across modules."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser
from app.models.enums import AllergySeverity
from app.models.patients import PatientAllergy
from app.services.patient_service import (
    branch_today,
    calculate_age,
    get_patient_in_scope,
    mask_phone,
)


@dataclass(frozen=True)
class PatientSummary:
    """Canonical patient summary fields owned by the Patients domain."""

    id: int
    code: str
    full_name: str
    age: int
    sex: str
    masked_phone: str
    status: str
    has_severe_allergy: bool

    @property
    def display_name(self) -> str:
        return self.full_name


def get_patient_summary(session: Session, ctx: CurrentUser, patient_id: int) -> PatientSummary:
    """Return scope-checked patient summary (age computed live from DOB, masked phone, allergy alert)."""
    patient = get_patient_in_scope(session, ctx, patient_id)
    on_date = branch_today(ctx.branch_timezone)
    has_severe = (
        session.scalar(
            select(PatientAllergy.id)
            .where(
                PatientAllergy.patient_id == patient.id,
                PatientAllergy.is_active.is_(True),
                PatientAllergy.severity == AllergySeverity.SEVERE.value,
            )
            .limit(1)
        )
        is not None
    )
    return PatientSummary(
        id=patient.id,
        code=patient.code,
        full_name=patient.full_name,
        age=calculate_age(patient.date_of_birth, on_date),
        sex=patient.sex,
        masked_phone=mask_phone(patient.phone),
        status=patient.status,
        has_severe_allergy=has_severe,
    )
