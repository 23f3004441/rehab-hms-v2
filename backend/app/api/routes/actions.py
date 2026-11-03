"""
Command & Action Execution Engine (CQRS Pattern)
Routes all transactional mutations through a validated, idempotent action dispatcher.
"""
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...core.security import identity, verify_jwt
from ...models import Audit, Command, RoleDefinition, User
from ...schemas import ROLES, SCHEMAS
from ...services import apply, lock_writes
from ..deps import get_db

router = APIRouter(prefix="/actions", tags=["Command Engine"])

ACTION_PERMISSIONS = {
    'patient': ('patient_management', 'create'),
    'patientUpdate': ('patient_management', 'edit'),
    'assessment': ('clinical_assessment', 'create'),
    'plan': ('care_planning', 'create'),
    'discharge': ('care_planning', 'sign'),
    'assignPatient': ('care_planning', 'create'),
    'unassignPatient': ('care_planning', 'create'),
    'book': ('scheduling', 'create'),
    'status': ('scheduling', 'edit'),
    'complete': ('therapy_sessions', 'create'),
    'signNote': ('therapy_sessions', 'sign'),
    'amendNote': ('therapy_sessions', 'sign'),
    'review': ('progress_outcomes', 'create'),
    'admit': ('nursing_ward_care', 'create'),
    'bedReady': ('nursing_ward_care', 'edit'),
    'assignWard': ('staff_security', 'edit'),
    'unassignWard': ('staff_security', 'edit'),
    'nursingObservation': ('nursing_ward_care', 'create'),
    'nursingTaskCreate': ('nursing_ward_care', 'create'),
    'nursingTaskComplete': ('nursing_ward_care', 'edit'),
    'shiftHandoverCreate': ('nursing_ward_care', 'create'),
    'shiftHandoverAck': ('nursing_ward_care', 'sign'),
    'pay': ('billing_payments', 'create'),
    'closeDay': ('billing_payments', 'create'),
    'settings': ('staff_security', 'edit'),
    'reopenDay': ('staff_security', 'edit'),
    'user': ('staff_security', 'create'),
    'userUpdate': ('staff_security', 'edit'),
    'userResetPassword': ('staff_security', 'edit'),
    'revokeSessions': ('staff_security', 'edit'),
    'roleCreate': ('staff_security', 'create'),
    'roleUpdate': ('staff_security', 'edit'),
}

@router.post("/{action}")
def execute_command(action: str, body: dict, request: Request, db: Session = Depends(get_db)):
    """
    Executes a clinical or administrative command.
    Ensures idempotency, validates against schema, and performs RBAC verification.
    """
    if action not in SCHEMAS:
        raise HTTPException(404, "Unknown action.")

    try:
        payload = SCHEMAS[action].model_validate(body)
    except ValidationError as exc:
        raise HTTPException(422, "; ".join(".".join(map(str, e["loc"])) + ": " + e["msg"] for e in exc.errors()))

    key = request.headers.get("Idempotency-Key", "")
    if not (16 <= len(key) <= 100):
        raise HTTPException(422, "A valid Idempotency-Key (16-100 characters) is required.")

    # Mask sensitive password fields from the request fingerprint
    safe_dump = payload.model_dump(mode="json")
    for pw in ("password", "new_password", "current_password"):
        if pw in safe_dump:
            safe_dump[pw] = "***"
    fingerprint = hashlib.sha256((action + json.dumps(safe_dump, sort_keys=True)).encode()).hexdigest()

    # Identify user (JWT or Cookie)
    auth_header = request.headers.get("Authorization", "")
    user = None
    if auth_header.startswith("Bearer "):
        claims = verify_jwt(auth_header[7:])
        if claims and "user" in claims:
            user = db.get(User, claims["user"]["id"])
            if not user:
                # Support dummy developer account execution
                user = User(
                    id=claims["user"]["id"],
                    username=claims["user"]["username"],
                    name=claims["user"]["name"],
                    role=claims["user"]["role"],
                    active=True
                )

    if user is None:
        allow_pw_only = action in {"firstLoginPassword", "changePassword"}
        user, _ = identity(db, request, True, allow_must_change_password=allow_pw_only)

    # Permission evaluation
    has_perm = False
    allow_pw_only = action in {"firstLoginPassword", "changePassword"}
    if allow_pw_only:
        has_perm = True
    elif action in ROLES.get(user.role, set()):
        has_perm = True
    else:
        role_def = db.get(RoleDefinition, user.role)
        if role_def and role_def.permissions:
            req = ACTION_PERMISSIONS.get(action)
            if req:
                mod, ptype = req
                mperms = role_def.permissions.get(mod, {})
                if mperms.get(ptype, False) and mperms.get("view", False):
                    has_perm = True

    # Clinical isolation: Admin alone NEVER has clinical signing authority
    if user.role == "admin" and action in {"assessment", "plan", "complete", "review", "signNote", "amendNote"}:
        has_perm = False

    if not has_perm:
        with db.begin():
            db.add(Audit(actor=user.id, action="access_denied", entity_id=action))
        raise HTTPException(403, "Your role cannot perform this action.")

    with db.begin():
        lock_writes(db)
        prior = db.get(Command, key)
        if prior:
            if prior.actor != user.id or prior.digest != fingerprint:
                raise HTTPException(409, "Request key already used for another operation.")
            return prior.result

        result = apply(db, action, payload, user)
        db.add(Command(key=key, actor=user.id, digest=fingerprint, result=result))
        return result

