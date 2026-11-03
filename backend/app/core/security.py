"""
Security & Authentication Core
Handles Argon2 password hashing, session tokens, CSRF protection, and JWT generation.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta
from typing import Tuple, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request

from .config import settings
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
# Session & CSRF Utilities (Legacy Cookie Flow)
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

# -----------------------------------------------------------------------------
# JWT Utilities (Vite + React Flow)
# -----------------------------------------------------------------------------
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _sign(msg: str) -> str:
    return _b64(hmac.new(settings.JWT_SECRET.encode(), msg.encode(), hashlib.sha256).digest())

def create_jwt(payload: dict, exp_seconds: int = settings.JWT_EXPIRE_SECONDS) -> str:
    """Generates an HS256-signed JSON Web Token."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {**payload, "iat": int(time.time()), "exp": int(time.time()) + exp_seconds}
    body = _b64(json.dumps(claims).encode())
    sig = _sign(f"{header}.{body}")
    return f"{header}.{body}.{sig}"

def verify_jwt(token: str) -> Optional[dict]:
    """Validates an HS256 JWT and returns payload dict, or None if invalid/expired."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, body, sig = parts
        if not hmac.compare_digest(_sign(f"{header}.{body}"), sig):
            return None
        padding = 4 - len(body) % 4
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * padding))
        if claims.get("exp", 0) < time.time():
            return None
        return claims
    except Exception:
        return None

# -----------------------------------------------------------------------------
# Development Dummy Credentials
# -----------------------------------------------------------------------------
DUMMY_CREDENTIALS = {
    "admin": {
        "password": "Admin@123456",
        "id": "dummy-admin",
        "name": "Admin User",
        "role": "admin",
        "must_change_password": False,
    },
    "doctor": {
        "password": "Doctor@123456",
        "id": "dummy-doctor",
        "name": "Dr. Rajesh Kumar",
        "role": "clinical_lead",
        "must_change_password": False,
    },
    "therapist": {
        "password": "Therapy@123456",
        "id": "dummy-therapist",
        "name": "Priya Sharma",
        "role": "therapist",
        "must_change_password": False,
    },
    "nurse": {
        "password": "Nurse@123456",
        "id": "dummy-nurse",
        "name": "Meena Patel",
        "role": "nurse",
        "must_change_password": False,
    },
    "reception": {
        "password": "Reception@123456",
        "id": "dummy-reception",
        "name": "Anita Singh",
        "role": "reception",
        "must_change_password": False,
    },
    "accounts": {
        "password": "Accounts@123456",
        "id": "dummy-accounts",
        "name": "Ramesh Gupta",
        "role": "accounts",
        "must_change_password": False,
    },
}

def authenticate_dummy(username: str, password: str) -> Optional[dict]:
    """Validates against dummy credentials for quick development testing."""
    user = DUMMY_CREDENTIALS.get(username.lower())
    if user and user["password"] == password:
        return {k: v for k, v in user.items() if k != "password"}
    return None

