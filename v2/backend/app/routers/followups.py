"""Follow-ups due endpoints."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import FollowupStatus
from app.schemas.calendar import (
    FollowupMoveDueDateRequest,
    FollowupOut,
    FollowupPageOut,
    FollowupReminderCreateRequest,
    FollowupReminderOut,
    FollowupUnreachableRequest,
)
from app.services.followup_service import (
    list_followups,
    mark_followup_unreachable,
    move_followup_due_date,
    record_followup_reminder,
)

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]

router = APIRouter(dependencies=[Depends(enforce_csrf)])


@router.get("/api/followups", response_model=FollowupPageOut)
def api_list_followups(
    status_filter: FollowupStatus | None = Query(default=None, alias="status"),
    overdue: bool = Query(default=False),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("calendar.book", "view")),
    db: Session = Depends(get_db),
) -> FollowupPageOut:
    return list_followups(
        db,
        ctx,
        status_filter=status_filter,
        overdue_only=overdue,
        date_from=date_from,
        date_to=date_to,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.post("/api/followups/{followup_id}/reminders", response_model=FollowupReminderOut, status_code=status.HTTP_201_CREATED)
def api_followup_reminder(
    followup_id: PositiveId,
    payload: FollowupReminderCreateRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> FollowupReminderOut:
    return record_followup_reminder(db, ctx, followup_id, payload)


@router.post("/api/followups/{followup_id}/unreachable", response_model=FollowupOut)
def api_followup_unreachable(
    followup_id: PositiveId,
    payload: FollowupUnreachableRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> FollowupOut:
    return mark_followup_unreachable(db, ctx, followup_id, payload)


@router.post("/api/followups/{followup_id}/move-due-date", response_model=FollowupOut)
def api_followup_move_due_date(
    followup_id: PositiveId,
    payload: FollowupMoveDueDateRequest,
    ctx: CurrentUser = Depends(require_permission("calendar.book", "edit")),
    db: Session = Depends(get_db),
) -> FollowupOut:
    return move_followup_due_date(db, ctx, followup_id, payload)
