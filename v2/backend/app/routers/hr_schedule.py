"""Admin working hours and approved leave endpoints."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import LeaveRequestStatus
from app.schemas.calendar import (
    LeaveCancelRequest,
    LeaveCreateRequest,
    LeaveCreateResponse,
    LeaveOut,
    WorkingHoursCopyRequest,
    WorkingHoursCopyResponse,
    WorkingHoursReplaceRequest,
    WorkingHoursReplaceResponse,
    WorkingHoursRowOut,
)
from app.services.hr_schedule_service import (
    cancel_leave,
    copy_staff_working_hours,
    create_approved_leave,
    get_staff_working_hours,
    list_leaves,
    replace_staff_working_hours,
)

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]

router = APIRouter(dependencies=[Depends(enforce_csrf)])


@router.get("/api/staff/{staff_id}/working-hours", response_model=list[WorkingHoursRowOut])
def api_get_working_hours(
    staff_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[WorkingHoursRowOut]:
    return get_staff_working_hours(db, ctx, staff_id)


@router.put("/api/staff/{staff_id}/working-hours", response_model=WorkingHoursReplaceResponse)
def api_replace_working_hours(
    staff_id: PositiveId,
    payload: WorkingHoursReplaceRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> WorkingHoursReplaceResponse:
    return replace_staff_working_hours(db, ctx, staff_id, payload)


@router.post("/api/hr/working-hours/copy", response_model=WorkingHoursCopyResponse)
def api_copy_working_hours(
    payload: WorkingHoursCopyRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> WorkingHoursCopyResponse:
    return copy_staff_working_hours(db, ctx, payload)


@router.get("/api/leave", response_model=list[LeaveOut])
def api_list_leave(
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    status_filter: LeaveRequestStatus | None = Query(default=None, alias="status"),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[LeaveOut]:
    return list_leaves(
        db,
        ctx,
        staff_id=staff_id,
        date_from=from_date,
        date_to=to_date,
        status_filter=status_filter,
    )


@router.post("/api/leave", response_model=LeaveCreateResponse, status_code=status.HTTP_201_CREATED)
def api_create_leave(
    payload: LeaveCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LeaveCreateResponse:
    return create_approved_leave(db, ctx, payload)


@router.post("/api/leave/{leave_id}/cancel", response_model=LeaveOut)
def api_cancel_leave(
    leave_id: PositiveId,
    payload: LeaveCancelRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LeaveOut:
    return cancel_leave(db, ctx, leave_id, payload)
