"""Settings, holiday, and autocorrect schemas."""
from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class SettingItemOut(BaseModel):
    key: str
    value: Any
    value_type: str
    label: str
    group: str
    help_text: str


class SettingUpdateRequest(BaseModel):
    value: Any


class HolidayCreateRequest(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=200)


class HolidayOut(BaseModel):
    id: int
    branch_id: int
    holiday_date: date
    name: str


class AutocorrectCreateRequest(BaseModel):
    typed: str = Field(min_length=1, max_length=120)
    replacement: str = Field(min_length=1, max_length=500)


class AutocorrectUpdateRequest(BaseModel):
    typed: str | None = Field(default=None, min_length=1, max_length=120)
    replacement: str | None = Field(default=None, min_length=1, max_length=500)


class AutocorrectOut(BaseModel):
    id: int
    branch_id: int
    typed: str
    replacement: str
