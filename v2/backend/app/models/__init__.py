"""SQLAlchemy models package exporting all canonical tables for Alembic."""
from __future__ import annotations

from app.models.foundation import (  # noqa: F401
    AuditLog,
    AuthSession,
    AutocorrectEntry,
    Branch,
    CodeCounter,
    Document,
    Holiday,
    Notification,
    Permission,
    RefItem,
    Role,
    RolePermission,
    Setting,
    Staff,
    StaffBranch,
    StaffRole,
    UserAccount,
)
