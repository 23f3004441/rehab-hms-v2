"""Authentication, current-user context, and break-glass schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class RoleSummaryOut(BaseModel):
    id: int
    name: str
    is_system: bool


class UserProfileOut(BaseModel):
    staff_id: int
    user_account_id: int
    username: str
    full_name: str
    branch_id: int
    branch_name: str
    must_change_password: bool
    roles: list[RoleSummaryOut]
    permissions: dict[str, str]
    menu: list[str]


class OkResponse(BaseModel):
    ok: bool = True


class BreakGlassRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


class BreakGlassResponse(BaseModel):
    patient_id: int
    granted_until: datetime
