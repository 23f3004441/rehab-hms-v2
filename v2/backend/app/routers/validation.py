"""Machine-readable validation rules endpoint shared with the frontend."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.permissions import CurrentUser, get_current_user_allow_pw_change
from app.core.validation import build_validation_catalogue

router = APIRouter()


@router.get("/api/validation-rules")
def get_validation_rules(
    _ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
) -> dict[str, Any]:
    """Return the active field validation catalogue for any signed-in user."""
    return build_validation_catalogue()
