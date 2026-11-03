"""
Global Centre State Sync API Route
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.security import identity, verify_jwt
from ...models import User
from ...services import lock_writes, state as get_centre_state
from ..deps import get_db

router = APIRouter(tags=["State Synchronization"])

@router.get("/state")
def get_state(request: Request, db: Session = Depends(get_db)):
    """
    Returns the complete aggregated centre state scoped to the authenticated user's role.
    Accepts either Bearer JWT Authorization header or cookie session.
    """
    auth_header = request.headers.get("Authorization", "")
    current_user = None

    if auth_header.startswith("Bearer "):
        claims = verify_jwt(auth_header[7:])
        if claims and "user" in claims:
            user_data = claims["user"]
            current_user = db.get(User, user_data.get("id"))
            if not current_user:
                # Fallback for dummy developer accounts
                current_user = User(
                    id=user_data.get("id", "dummy"),
                    username=user_data.get("username", "dummy"),
                    name=user_data.get("name", "User"),
                    role=user_data.get("role", "admin"),
                    active=True
                )

    if current_user is None:
        current_user, _ = identity(db, request)

    with db.begin():
        lock_writes(db)
        return get_centre_state(db, current_user)

