import hashlib, secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import select, delete
from .models import User, LoginSession, now

hasher = PasswordHasher()

def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def verify(password: str, stored: str) -> bool:
    try:
        return hasher.verify(stored, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False

def identity(db, request: Request, write: bool = False, allow_must_change_password: bool = False):
    token = request.cookies.get('restore_session', '')
    session = db.get(LoginSession, digest(token)) if token else None
    if not session or session.expires.replace(tzinfo=now().tzinfo) <= now():
        raise HTTPException(401, 'Please sign in.')
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise HTTPException(401, 'Account unavailable.')
    if write and not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), session.csrf):
        raise HTTPException(403, 'Invalid request token. Refresh and retry.')
    if user.must_change_password and not allow_must_change_password:
        raise HTTPException(403, 'Password change required before accessing the application.')
    return user, session

def create_session(db, user: User):
    token = secrets.token_urlsafe(48)
    session = LoginSession(
        token_hash=digest(token),
        user_id=user.id,
        csrf=secrets.token_urlsafe(32),
        expires=now() + timedelta(hours=8)
    )
    db.add(session)
    return token, session

def revoke_user_sessions(db, user_id: str, except_token_hash: str | None = None):
    stmt = delete(LoginSession).where(LoginSession.user_id == user_id)
    if except_token_hash:
        stmt = stmt.where(LoginSession.token_hash != except_token_hash)
    db.execute(stmt)
