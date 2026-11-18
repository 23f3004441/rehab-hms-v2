"""
Audit Trail API Route
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.security import identity
from ...models import Audit, RoleDefinition
from ..deps import get_db

router = APIRouter(tags=["Audit"])

@router.get("/audit")
def get_audit_trail(request: Request, db: Session = Depends(get_db)):
    """Returns the most recent 500 audit events. Administrator or Security Audit access required."""
    user, _ = identity(db, request)

    role_def = db.get(RoleDefinition, user.role)
    has_perm = user.role in ("super_admin", "admin") or bool(role_def and role_def.permissions and role_def.permissions.get("staff_security", {}).get("view"))
    if not has_perm:
        raise HTTPException(403, "Administrator or Security Audit access required.")

    return [
        {"id": a.id, "actor": a.actor, "action": a.action, "entity": a.entity_id, "at": a.at.isoformat()}
        for a in db.scalars(select(Audit).order_by(Audit.at.desc()).limit(500))
    ]

