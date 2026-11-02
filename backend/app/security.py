import hashlib, secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import select
from .models import User, LoginSession, now

hasher = PasswordHasher()
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def verify(password, stored):
    try: return hasher.verify(stored, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError): return False

def identity(db, request: Request, write=False):
    token = request.cookies.get('restore_session', '')
    session = db.get(LoginSession, digest(token)) if token else None
    if not session or session.expires.replace(tzinfo=now().tzinfo) <= now():
        raise HTTPException(401, 'Please sign in.')
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise HTTPException(401, 'Account unavailable.')
    if write and not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), session.csrf):
        raise HTTPException(403, 'Invalid request token. Refresh and retry.')
    return user, session

def create_session(db, user):
    token = secrets.token_urlsafe(48)
    session = LoginSession(token_hash=digest(token), user_id=user.id, csrf=secrets.token_urlsafe(32), expires=now()+timedelta(hours=8))
    db.add(session)
    return token, session
