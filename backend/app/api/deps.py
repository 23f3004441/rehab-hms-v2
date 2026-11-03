"""
API Dependencies
Provides dependency injection helpers for database sessions and authentication.
"""
from typing import Generator
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core.security import verify_jwt, identity
from ..models import User

def get_db(request: Request) -> Generator[Session, None, None]:
    """Provides a transactional database session per request."""
    session_factory = request.app.state.sessions
    with session_factory() as db:
        yield db

def get_current_user_jwt(request: Request) -> dict:
    """Extracts and verifies JWT token from Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(401, "Not authenticated.")
    token = auth_header[7:]
    claims = verify_jwt(token)
    if not claims or "user" not in claims:
        raise HTTPException(401, "Token expired or invalid.")
    return claims["user"]

