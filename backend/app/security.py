"""
Security Module Proxy (Backward Compatibility)
Re-exports security utilities from app.core.security.
"""
from .core.security import (
    hasher,
    digest,
    verify,
    identity,
    create_session,
    revoke_user_sessions,
    create_jwt,
    verify_jwt,
    authenticate_dummy,
)

__all__ = [
    "hasher",
    "digest",
    "verify",
    "identity",
    "create_session",
    "revoke_user_sessions",
    "create_jwt",
    "verify_jwt",
    "authenticate_dummy",
]
