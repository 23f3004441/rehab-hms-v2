"""Settings, holiday, and autocorrect schemas."""
from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, field_validator

from app.core.validation import StrictRequestModel, clean_text, validate_holiday_date


class SettingItemOut(BaseModel):
    key: str
    value: Any
    value_type: str
    label: str
    group: str
    help_text: str


class SettingUpdateRequest(StrictRequestModel):
    value: Any


class HolidayCreateRequest(StrictRequestModel):
    holiday_date: date
    name: str

    @field_validator("holiday_date")
    @classmethod
    def _v_date(cls, v: date) -> date:
        return validate_holiday_date(v)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Holiday name")
        assert val is not None
        return val


class HolidayOut(BaseModel):
    id: int
    branch_id: int
    holiday_date: date
    name: str


class AutocorrectCreateRequest(StrictRequestModel):
    typed: str
    replacement: str

    @field_validator("typed")
    @classmethod
    def _v_typed(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Shortcut")
        assert val is not None
        return val

    @field_validator("replacement")
    @classmethod
    def _v_replacement(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Replacement")
        assert val is not None
        return val


class AutocorrectUpdateRequest(StrictRequestModel):
    typed: str | None = None
    replacement: str | None = None

    @field_validator("typed")
    @classmethod
    def _v_typed(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Shortcut")

    @field_validator("replacement")
    @classmethod
    def _v_replacement(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Replacement")


class AutocorrectOut(BaseModel):
    id: int
    branch_id: int
    typed: str
    replacement: str
