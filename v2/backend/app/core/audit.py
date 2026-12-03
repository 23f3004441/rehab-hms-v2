"""Transactional audit helper with automatic secret redaction."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.core.config import utc_now
from app.models.foundation import AuditLog

REDACTED_KEYS: frozenset[str] = frozenset({"password", "password_hash", "token", "token_hash"})
REDACTED_VALUE = "[REDACTED]"


class AuditContextLike(Protocol):
    staff_id: int | None
    user_account_id: int | None
    branch_id: int | None
    ip: str | None


def _sanitize_value(value: Any, *, key_name: str | None = None) -> Any:
    if key_name is not None and key_name.lower() in REDACTED_KEYS:
        return REDACTED_VALUE
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _sanitize_value(v, key_name=str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_value(item) for item in value]
    return str(value)


def redact_secrets(payload: Any) -> Any:
    """Return a JSON-serializable copy of payload with sensitive keys redacted."""
    if payload is None:
        return None
    return _sanitize_value(payload)


def write_audit(
    session: Session,
    ctx: AuditContextLike | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    before: Any = None,
    after: Any = None,
    patient_id: int | None = None,
    episode_id: int | None = None,
    reason: str | None = None,
    *,
    staff_id: int | None = None,
    user_account_id: int | None = None,
    branch_id: int | None = None,
    ip: str | None = None,
) -> AuditLog:
    """Append an audit_log entry inside the caller's active database transaction."""
    row = AuditLog(
        at=utc_now(),
        staff_id=staff_id if staff_id is not None else (ctx.staff_id if ctx else None),
        user_account_id=user_account_id
        if user_account_id is not None
        else (ctx.user_account_id if ctx else None),
        branch_id=branch_id if branch_id is not None else (ctx.branch_id if ctx else None),
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        patient_id=patient_id,
        episode_id=episode_id,
        before_json=redact_secrets(before),
        after_json=redact_secrets(after),
        reason=reason,
        ip=ip if ip is not None else (ctx.ip if ctx else None),
    )
    session.add(row)
    return row
