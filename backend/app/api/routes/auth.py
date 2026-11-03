"""
Authentication API Routes
Provides both modern JWT authentication (for Vite+React) and cookie sessions (for legacy client).
"""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import settings
from ...core.security import (
    authenticate_dummy,
    create_jwt,
    create_session,
    digest,
    hasher,
    identity,
    verify,
    verify_jwt,
)
from ...models import Audit, LoginAttempt, User, now
from ...schemas import LoginInput
from ...services import lock_writes
from ..deps import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])

DUMMY_HASH = hasher.hash("not-a-valid-password-for-any-account")

# -----------------------------------------------------------------------------
# JWT Authentication Routes (Modern React Frontend)
# -----------------------------------------------------------------------------
@router.post("/login-jwt")
def login_jwt(body: LoginInput, db: Session = Depends(get_db)):
    """Authenticates staff via username/password and returns a bearer JWT token."""
    user_dict = None

    # In development or testing, permit dummy credentials for rapid developer login
    if not settings.is_production:
        user_dict = authenticate_dummy(body.username, body.password)

    # If no dummy match, verify against persistent database users
    if user_dict is None:
        user = db.scalar(select(User).where(User.username == body.username.lower()))
        if user and user.active and verify(body.password, user.password_hash):
            user_dict = {
                "id": user.id,
                "username": user.username,
                "name": user.name,
                "role": user.role,
                "must_change_password": user.must_change_password,
            }

    if user_dict is None:
        raise HTTPException(401, "Invalid username or password.")

    token = create_jwt({
        "sub": user_dict["id"],
        "role": user_dict["role"],
        "user": user_dict,
    })
    return {"token": token, "user": user_dict}

@router.get("/me-jwt")
def me_jwt(request: Request):
    """Returns the current user profile decoded from the Bearer JWT token."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(401, "Not authenticated.")
    token = auth_header[7:]
    claims = verify_jwt(token)
    if not claims or "user" not in claims:
        raise HTTPException(401, "Token expired or invalid.")
    return {"user": claims["user"]}

@router.post("/logout-jwt")
def logout_jwt():
    """Client-side token disposal acknowledgement."""
    return {"ok": True}

# -----------------------------------------------------------------------------
# Cookie Session Routes (Legacy Vanilla Client Compatibility)
# -----------------------------------------------------------------------------
@router.post("/login")
def login_cookie(body: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticates staff with rate-limiting and sets an HttpOnly session cookie."""
    ip = request.client.host if request.client else "unknown"
    keys = [digest(ip), digest(ip + ":" + body.username.lower())]
    
    with db.begin():
        lock_writes(db)
        cutoff = now() - timedelta(minutes=15)
        for i, key in enumerate(keys):
            count = db.scalar(
                select(func.count()).select_from(LoginAttempt).where(LoginAttempt.key == key, LoginAttempt.at > cutoff)
            )
            if count >= (50 if i == 0 else 10):
                raise HTTPException(429, "Too many attempts. Try again later.")

        user = db.scalar(select(User).where(User.username == body.username.lower()))
        valid = verify(body.password, user.password_hash if user else DUMMY_HASH)

        if not user or not user.active or not valid:
            for key in keys:
                db.add(LoginAttempt(key=key))
            raise HTTPException(401, "Invalid username or password.")

        token, login_session = create_session(db, user)
        db.add(Audit(actor=user.id, action="login", entity_id=user.id))

    secure_cookie = settings.is_production
    response.set_cookie(
        "restore_session",
        token,
        httponly=True,
        secure=secure_cookie,
        samesite="strict",
        max_age=28800,
        path="/"
    )
    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "role": user.role,
            "must_change_password": user.must_change_password
        },
        "csrf": login_session.csrf
    }

@router.get("/me")
def me_cookie(request: Request, db: Session = Depends(get_db)):
    """Resolves identity from cookie session."""
    user, login_session = identity(db, request, allow_must_change_password=True)
    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "role": user.role,
            "must_change_password": user.must_change_password
        },
        "csrf": login_session.csrf
    }

@router.post("/logout")
def logout_cookie(request: Request, response: Response, db: Session = Depends(get_db)):
    """Revokes active cookie session."""
    with db.begin():
        _, login_session = identity(db, request, True, allow_must_change_password=True)
        db.delete(login_session)
    response.delete_cookie("restore_session", path="/")
    return {"ok": True}

