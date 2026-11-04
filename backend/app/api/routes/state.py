"""
Global Centre State Sync API Route
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.security import identity
from ...services import lock_writes, state as get_centre_state
from ..deps import get_db

router = APIRouter(tags=["State Synchronization"])

@router.get("/state")
def get_state(request: Request, db: Session = Depends(get_db)):
    """Returns the complete aggregated centre state scoped to the signed-in user's role."""
    current_user, _ = identity(db, request)

    # The identity lookup above already auto-began a transaction (SQLAlchemy 2.x),
    # so a second db.begin() would raise. This read runs in that transaction;
    # get_db rolls it back on close, which also releases the advisory lock.
    lock_writes(db)
    return get_centre_state(db, current_user)

