"""
Audit Trail API Route
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.security import identity
from ...models import Audit
from ..deps import get_db

router = APIRouter(tags=["Audit"])

@router.get("/audit")
def get_audit_trail(request: Request, db: Session = Depends(get_db)):
    """Returns the most recent 500 audit events. Administrator access required."""
    user, _ = identity(db, request)

    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")

    return [
        {"id": a.id, "actor": a.actor, "action": a.action, "entity": a.entity_id, "at": a.at.isoformat()}
        for a in db.scalars(select(Audit).order_by(Audit.at.desc()).limit(500))
    ]

