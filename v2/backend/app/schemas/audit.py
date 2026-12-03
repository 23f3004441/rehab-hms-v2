"""Audit log query and response schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditEntryOut(BaseModel):
    id: int
    at: datetime
    staff_id: int | None
    staff_name: str | None
    user_account_id: int | None
    branch_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    patient_id: int | None
    episode_id: int | None
    before_json: Any | None
    after_json: Any | None
    reason: str | None
    ip: str | None


class AuditPageOut(BaseModel):
    items: list[AuditEntryOut]
    total: int
    page: int
    page_size: int
