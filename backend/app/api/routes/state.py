"""
Global Centre State Sync API Route
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.security import identity
from ...reference_data import get_reference_registry
from ...services import lock_writes, state as get_centre_state
from ..deps import get_db

router = APIRouter(tags=["State Synchronization"])

from typing import Optional

@router.get("/state")
def get_state(
    request: Request,
    active_only: bool = False,
    recent_days: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Returns aggregated centre state scoped to the signed-in user's role (supports selective lightweight loads)."""
    current_user, _ = identity(db, request)

    # The identity lookup above already auto-began a transaction (SQLAlchemy 2.x),
    # so a second db.begin() would raise. This read runs in that transaction;
    # get_db rolls it back on close, which also releases the advisory lock.
    lock_writes(db)
    return get_centre_state(db, current_user, active_only=active_only, recent_days=recent_days)


@router.get("/reference-data")
def get_reference_data(request: Request, db: Session = Depends(get_db)):
    """Return canonical reference enumerations for authenticated users."""
    identity(db, request)
    return get_reference_registry()

