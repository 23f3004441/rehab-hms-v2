"""Authentication, current-user context, and break-glass schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, field_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_password_text,
    validate_reason,
)


class LoginRequest(StrictRequestModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def _v_username(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Username")
        assert val is not None
        return val

    @field_validator("password")
    @classmethod
    def _v_password(cls, v: str) -> str:
        return validate_password_text(v, min_length=1)


class ChangePasswordRequest(StrictRequestModel):
    current_password: str
    new_password: str

    @field_validator("current_password")
    @classmethod
    def _v_cur(cls, v: str) -> str:
        return validate_password_text(v, min_length=1)

    @field_validator("new_password")
    @classmethod
    def _v_new(cls, v: str) -> str:
        return validate_password_text(v, min_length=8)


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


class BreakGlassRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=2000, required=True)
        assert val is not None
        return val


class BreakGlassResponse(BaseModel):
    patient_id: int
    granted_until: datetime
