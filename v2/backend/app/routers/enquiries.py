"""Enquiry list, create, update, follow-up, lost, and conversion endpoints."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import EnquiryStatus
from app.schemas.enquiries import (
    EnquiryConvertRequest,
    EnquiryCreateRequest,
    EnquiryDetailOut,
    EnquiryFollowupCreateRequest,
    EnquiryLostRequest,
    EnquiryPageOut,
    EnquiryUpdateRequest,
)
from app.services import enquiry_service

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


@router.get("/api/enquiries", response_model=EnquiryPageOut)
def list_enquiries(
    q: str | None = Query(default=None, max_length=100),
    status_filter: EnquiryStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("patients.list", "view")),
    db: Session = Depends(get_db),
) -> EnquiryPageOut:
    return enquiry_service.list_enquiries(
        db, ctx, q=q, status_filter=status_filter, page=page, page_size=page_size
    )


@router.get("/api/enquiries/{enquiry_id}", response_model=EnquiryDetailOut)
def get_enquiry(
    enquiry_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("patients.list", "view")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.get_enquiry_detail(db, ctx, enquiry_id)


@router.post("/api/enquiries", response_model=EnquiryDetailOut, status_code=status.HTTP_201_CREATED)
def create_enquiry(
    payload: EnquiryCreateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.create_enquiry(db, ctx, payload)


@router.put("/api/enquiries/{enquiry_id}", response_model=EnquiryDetailOut)
def update_enquiry(
    enquiry_id: PositiveId,
    payload: EnquiryUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.update_enquiry(db, ctx, enquiry_id, payload)


@router.post("/api/enquiries/{enquiry_id}/followups", response_model=EnquiryDetailOut)
def add_followup(
    enquiry_id: PositiveId,
    payload: EnquiryFollowupCreateRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.add_followup(db, ctx, enquiry_id, payload.note)


@router.post("/api/enquiries/{enquiry_id}/lost", response_model=EnquiryDetailOut)
def mark_lost(
    enquiry_id: PositiveId,
    payload: EnquiryLostRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.mark_enquiry_lost(db, ctx, enquiry_id, payload.reason)


@router.post("/api/enquiries/{enquiry_id}/convert", response_model=EnquiryDetailOut)
def convert_enquiry(
    enquiry_id: PositiveId,
    payload: EnquiryConvertRequest,
    ctx: CurrentUser = Depends(require_permission("patients.register", "edit")),
    db: Session = Depends(get_db),
) -> EnquiryDetailOut:
    return enquiry_service.convert_enquiry(db, ctx, enquiry_id, payload.patient_id)
