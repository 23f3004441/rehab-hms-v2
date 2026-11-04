"""
Security & Authentication Core
Handles Argon2 password hashing, cookie session tokens and CSRF protection.
"""
import hashlib
import secrets
from datetime import timedelta
from typing import Tuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request

from ..models import LoginSession, User, now

hasher = PasswordHasher()

# -----------------------------------------------------------------------------
# Password & Hash Utilities
# -----------------------------------------------------------------------------
def digest(value: str) -> str:
    """Computes a SHA-256 hex digest of a string."""
    return hashlib.sha256(value.encode()).hexdigest()

def verify(password: str, stored_hash: str) -> bool:
    """Verifies a plain password against an Argon2 hash."""
    try:
        return hasher.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False

# -----------------------------------------------------------------------------
# Session & CSRF Utilities (Cookie Flow)
# -----------------------------------------------------------------------------
def identity(
    db, 
    request: Request, 
    write: bool = False, 
    allow_must_change_password: bool = False
) -> Tuple[User, LoginSession]:
    """Resolves current user and active session from cookie and CSRF headers."""
    token = request.cookies.get("restore_session", "")
    session = db.get(LoginSession, digest(token)) if token else None
    
    if not session or session.expires.replace(tzinfo=now().tzinfo) <= now():
        raise HTTPException(401, "Please sign in.")
        
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Account unavailable.")
        
    if write and not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), session.csrf):
        raise HTTPException(403, "Invalid request token. Refresh and retry.")
        
    if user.must_change_password and not allow_must_change_password:
        raise HTTPException(403, "Password change required before accessing the application.")
        
    return user, session

def create_session(db, user: User) -> Tuple[str, LoginSession]:
    """Creates a new login session and returns raw token and model."""
    raw_token = secrets.token_urlsafe(48)
    session = LoginSession(
        token_hash=digest(raw_token),
        user_id=user.id,
        csrf=secrets.token_urlsafe(32),
        expires=now() + timedelta(hours=8)
    )
    db.add(session)
    return raw_token, session

def revoke_user_sessions(db, user_id: str, except_token_hash: str | None = None):
    """Revokes all sessions for a user, optionally preserving one active token."""
    from sqlalchemy import delete
    stmt = delete(LoginSession).where(LoginSession.user_id == user_id)
    if except_token_hash:
        stmt = stmt.where(LoginSession.token_hash != except_token_hash)
    db.execute(stmt)
