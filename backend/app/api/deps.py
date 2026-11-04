"""
API Dependencies
Provides dependency injection helpers for database sessions.
"""
from typing import Generator
from fastapi import Request
from sqlalchemy.orm import Session

def get_db(request: Request) -> Generator[Session, None, None]:
    """Provides a database session per request; it is closed (rolled back if uncommitted) afterwards."""
    session_factory = request.app.state.sessions
    with session_factory() as db:
        yield db
