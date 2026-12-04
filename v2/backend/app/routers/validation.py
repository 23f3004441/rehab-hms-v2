"""Machine-readable validation rules endpoint shared with the frontend."""
from __future__ import annotations

from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import utc_now
from app.core.permissions import CurrentUser, get_current_user_allow_pw_change
from app.core.settings_registry import get_setting
from app.core.validation import build_validation_catalogue
from app.db.deps import get_db

router = APIRouter()


@router.get("/api/validation-rules")
def get_validation_rules(
    ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the active field validation catalogue for any signed-in user."""
    horizon = get_setting(db, ctx.branch_id, "booking_horizon_days")
    on_date: date = utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()
    return build_validation_catalogue(on_date=on_date, booking_horizon_days=horizon)
