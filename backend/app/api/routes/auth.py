"""
Authentication API Routes
HttpOnly cookie sessions with CSRF tokens and database-backed login throttling.
"""
import os
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import settings
from ...core.security import create_session, digest, hasher, identity, verify
from ...models import Audit, LoginAttempt, User, now
from ...schemas import LoginInput
from ...services import lock_writes
from ..deps import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])

DUMMY_HASH = hasher.hash("not-a-valid-password-for-any-account")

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

        invalid = not user or not user.active or not valid
        if invalid:
            # Recorded inside the transaction; the 401 is raised only after the
            # commit below so failed attempts persist and throttling works.
            for key in keys:
                db.add(LoginAttempt(key=key))
        else:
            token, login_session = create_session(db, user)
            db.add(Audit(actor=user.id, action="login", entity_id=user.id))

    if invalid:
        raise HTTPException(401, "Invalid username or password.")

    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    secure_cookie = settings.is_production or is_https or os.getenv("FORCE_SECURE_COOKIE", "false").lower() == "true"
    response.set_cookie(
        "restore_session",
        token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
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

