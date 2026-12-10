"""Lab API router: test catalogue, orders, sample collection, results, release, and external referrals."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser, get_current_user, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import LabRequestStatus
from app.schemas.admin import LabTestCreateRequest, LabTestOut
from app.schemas.lab import (
    ExternalReferralCreateRequest,
    ExternalReferralOut,
    ExternalReferralReceiveRequest,
    LabOptionsOut,
    LabRequestCancelRequest,
    LabRequestCreateRequest,
    LabRequestOut,
    LabRequestPageOut,
    LabResultsSubmitRequest,
)
from app.services import lab_service

router = APIRouter(prefix="/api/lab", dependencies=[Depends(enforce_csrf)])
PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


def _require_lab_order_perm(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not (
        ctx.has_permission("lab", "edit")
        or ctx.has_permission("assessment", "edit")
        or ctx.has_permission("careplan.clinical", "edit")
    ):
        raise AppError(status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED", "Missing permission to order lab tests.")
    return ctx


def _require_lab_tests_view(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not (
        ctx.has_permission("lab", "view")
        or ctx.has_permission("assessment", "view")
        or ctx.has_permission("careplan.clinical", "view")
    ):
        raise AppError(status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED", "Missing permission to view lab tests.")
    return ctx


@router.get("/options", response_model=LabOptionsOut)
def api_lab_options(
    _ctx: CurrentUser = Depends(require_permission("lab", "view")),
) -> LabOptionsOut:
    return lab_service.get_lab_options()


@router.get("/tests", response_model=list[LabTestOut])
def api_list_lab_tests(
    q: str | None = Query(default=None, max_length=100),
    active_only: bool = Query(default=False),
    ctx: CurrentUser = Depends(_require_lab_tests_view),
    db: Session = Depends(get_db),
) -> list[LabTestOut]:
    return lab_service.list_lab_tests(db, ctx, q=q, active_only=active_only)


@router.post("/tests", response_model=LabTestOut, status_code=status.HTTP_201_CREATED)
def api_create_lab_test(
    payload: LabTestCreateRequest,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabTestOut:
    return lab_service.create_lab_test(db, ctx, payload)


@router.post("/tests/{test_id}/deactivate", response_model=LabTestOut)
def api_deactivate_lab_test(
    test_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabTestOut:
    return lab_service.deactivate_lab_test(db, ctx, test_id)


@router.get("/requests", response_model=LabRequestPageOut)
def api_list_lab_requests(
    q: str | None = Query(default=None, max_length=100),
    status_filter: LabRequestStatus | None = Query(default=None, alias="status"),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("lab", "view")),
    db: Session = Depends(get_db),
) -> LabRequestPageOut:
    return lab_service.list_lab_requests(
        db,
        ctx,
        q=q,
        status_filter=status_filter,
        patient_id=patient_id,
        page=page,
        page_size=page_size,
    )


@router.get("/requests/{request_id}", response_model=LabRequestOut)
def api_get_lab_request(
    request_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("lab", "view")),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.get_lab_request_detail(db, ctx, request_id)


@router.post("/requests", response_model=LabRequestOut, status_code=status.HTTP_201_CREATED)
def api_create_lab_request(
    payload: LabRequestCreateRequest,
    ctx: CurrentUser = Depends(_require_lab_order_perm),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.create_lab_request(db, ctx, payload)


@router.post("/requests/{request_id}/collect", response_model=LabRequestOut)
def api_collect_sample(
    request_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.collect_lab_sample(db, ctx, request_id)


@router.put("/requests/{request_id}/results", response_model=LabRequestOut)
def api_submit_results(
    request_id: PositiveId,
    payload: LabResultsSubmitRequest,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.submit_lab_results(db, ctx, request_id, payload)


@router.post("/requests/{request_id}/release", response_model=LabRequestOut)
def api_release_results(
    request_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.release_lab_results(db, ctx, request_id)


@router.post("/requests/{request_id}/cancel", response_model=LabRequestOut)
def api_cancel_lab_request(
    request_id: PositiveId,
    payload: LabRequestCancelRequest,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> LabRequestOut:
    return lab_service.cancel_lab_request(db, ctx, request_id, payload)


@router.get("/external-referrals", response_model=list[ExternalReferralOut])
def api_list_external_referrals(
    ctx: CurrentUser = Depends(require_permission("lab", "view")),
    db: Session = Depends(get_db),
) -> list[ExternalReferralOut]:
    return lab_service.list_external_referrals(db, ctx)


@router.post("/requests/{request_id}/external-referrals", response_model=ExternalReferralOut, status_code=status.HTTP_201_CREATED)
def api_create_external_referral(
    request_id: PositiveId,
    payload: ExternalReferralCreateRequest,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> ExternalReferralOut:
    return lab_service.create_external_referral(db, ctx, request_id, payload)


@router.post("/external-referrals/{referral_id}/receive", response_model=ExternalReferralOut)
def api_receive_external_referral(
    referral_id: PositiveId,
    payload: ExternalReferralReceiveRequest,
    ctx: CurrentUser = Depends(require_permission("lab", "edit")),
    db: Session = Depends(get_db),
) -> ExternalReferralOut:
    return lab_service.receive_external_referral(db, ctx, referral_id, payload)
