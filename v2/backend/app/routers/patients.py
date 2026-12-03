"""Patient directory, registration, duplicate check, guardians, allergies, and status endpoints."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser, get_current_user, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import PatientStatus
from app.schemas.patients import (
    AllergyInput,
    AllergyOut,
    AllergyUpdateRequest,
    GuardianCreateRequest,
    GuardianDeactivateRequest,
    GuardianOut,
    GuardianUpdateRequest,
    PatientCreateRequest,
    PatientDetailOut,
    PatientDuplicateCheckRequest,
    PatientDuplicateCheckResponse,
    PatientOptionsOut,
    PatientPageOut,
    PatientStatusChangeRequest,
    PatientUpdateRequest,
)
from app.services import patient_service

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


def _require_patient_access(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not (ctx.has_permission("patients.list", "view") or ctx.has_permission("patients.register", "view")):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PERMISSION_DENIED",
            "Missing permission patients.list or patients.register",
        )
    return ctx


@router.get("/api/patients/options", response_model=PatientOptionsOut)
def get_options(
    _ctx: CurrentUser = Depends(_require_patient_access),
    db: Session = Depends(get_db),
) -> PatientOptionsOut:
    return patient_service.get_patient_options(db)


@router.get("/api/patients", response_model=PatientPageOut)
def list_patients(
    q: str | None = Query(default=None, max_length=100),
    status_filter: PatientStatus | None = Query(default=None, alias="status"),
    not_yet_booked: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("patients.list", "view")),
    db: Session = Depends(get_db),
) -> PatientPageOut:
    return patient_service.list_patients(
        db,
        ctx,
        q=q,
        status_filter=status_filter,
        not_yet_booked=not_yet_booked,
        page=page,
        page_size=page_size,
    )


@router.post("/api/patients/check-duplicate", response_model=PatientDuplicateCheckResponse)
def check_duplicate(
    payload: PatientDuplicateCheckRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> PatientDuplicateCheckResponse:
    return patient_service.check_patient_duplicates(db, ctx, payload)


@router.post("/api/patients", response_model=PatientDetailOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> PatientDetailOut:
    return patient_service.register_patient(db, ctx, payload)


@router.get("/api/patients/{patient_id}", response_model=PatientDetailOut)
def get_patient(
    patient_id: PositiveId,
    include_inactive_guardians: bool = Query(default=False),
    ctx: CurrentUser = Depends(require_permission("patients.list", "view")),
    db: Session = Depends(get_db),
) -> PatientDetailOut:
    return patient_service.get_patient_detail(
        db,
        ctx,
        patient_id,
        include_inactive_guardians=include_inactive_guardians,
    )


@router.put("/api/patients/{patient_id}", response_model=PatientDetailOut)
def update_patient(
    patient_id: PositiveId,
    payload: PatientUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> PatientDetailOut:
    return patient_service.update_patient(db, ctx, patient_id, payload)


@router.post(
    "/api/patients/{patient_id}/guardians",
    response_model=GuardianOut,
    status_code=status.HTTP_201_CREATED,
)
def create_guardian(
    patient_id: PositiveId,
    payload: GuardianCreateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> GuardianOut:
    return patient_service.add_guardian(db, ctx, patient_id, payload)


@router.put("/api/patients/{patient_id}/guardians/{guardian_id}", response_model=GuardianOut)
def update_guardian(
    patient_id: PositiveId,
    guardian_id: PositiveId,
    payload: GuardianUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> GuardianOut:
    return patient_service.update_guardian(db, ctx, patient_id, guardian_id, payload)


@router.post(
    "/api/patients/{patient_id}/guardians/{guardian_id}/deactivate",
    response_model=GuardianOut,
)
def deactivate_guardian(
    patient_id: PositiveId,
    guardian_id: PositiveId,
    payload: GuardianDeactivateRequest | None = Body(default=None),
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> GuardianOut:
    return patient_service.deactivate_guardian(
        db,
        ctx,
        patient_id,
        guardian_id,
        reason=payload.reason if payload else None,
    )


@router.post(
    "/api/patients/{patient_id}/allergies",
    response_model=AllergyOut,
    status_code=status.HTTP_201_CREATED,
)
def create_allergy(
    patient_id: PositiveId,
    payload: AllergyInput,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> AllergyOut:
    return patient_service.add_allergy(db, ctx, patient_id, payload)


@router.put("/api/patients/{patient_id}/allergies/{allergy_id}", response_model=AllergyOut)
def update_allergy(
    patient_id: PositiveId,
    allergy_id: PositiveId,
    payload: AllergyUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> AllergyOut:
    return patient_service.update_allergy(db, ctx, patient_id, allergy_id, payload)


@router.post("/api/patients/{patient_id}/deactivate", response_model=PatientDetailOut)
def deactivate_patient(
    patient_id: PositiveId,
    payload: PatientStatusChangeRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PatientDetailOut:
    return patient_service.change_patient_status(
        db, ctx, patient_id, activate=False, reason=payload.reason
    )


@router.post("/api/patients/{patient_id}/reactivate", response_model=PatientDetailOut)
def reactivate_patient(
    patient_id: PositiveId,
    payload: PatientStatusChangeRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PatientDetailOut:
    return patient_service.change_patient_status(
        db, ctx, patient_id, activate=True, reason=payload.reason
    )
