"""Canonical setting definitions, types, labels, groups, validation, and defaults for v2."""
from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.foundation import Setting

_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class RefundPolicyValue(BaseModel):
    mode: Literal["full", "partial", "none"]
    partial_percent: int = Field(ge=0, le=100)


class DayHoursValue(BaseModel):
    open: str | None = None
    close: str | None = None

    @field_validator("open", "close")
    @classmethod
    def _validate_hhmm(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not _TIME_RE.match(value):
            raise ValueError("Time must be HH:MM in 24-hour format")
        return value


class CentreHoursValue(BaseModel):
    monday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="19:00"))
    tuesday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="19:00"))
    wednesday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="19:00"))
    thursday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="19:00"))
    friday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="19:00"))
    saturday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open="09:00", close="17:00"))
    sunday: DayHoursValue = Field(default_factory=lambda: DayHoursValue(open=None, close=None))


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    value_type: str
    label: str
    group: str
    default: Any
    description: str


def _validate_non_negative_int(value: Any, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"Expected integer >= {minimum}, got {value!r}")
    return value


def _validate_positive_int_list(value: Any) -> list[int]:
    if not isinstance(value, list) or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in value):
        raise ValueError("Expected list of positive integers")
    return value


def _validate_str_list(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError("Expected list of strings")
    return value


def _validate_nullable_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("Expected positive integer or null")
    return value


def _validate_str(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected string")
    return value


SETTINGS_REGISTRY: dict[str, SettingDefinition] = {
    "episode_window_days": SettingDefinition(
        key="episode_window_days",
        value_type="int",
        label="Episode reopen window (days)",
        group="Follow-ups",
        default=30,
        description="Days within which a returning patient reopens the previous episode (0 means every return opens a new episode).",
    ),
    "followup_weeks": SettingDefinition(
        key="followup_weeks",
        value_type="list[int]",
        label="Follow-up weeks",
        group="Follow-ups",
        default=[2, 6],
        description="Post-discharge follow-up schedule in weeks.",
    ),
    "unattended_registration_flag_days": SettingDefinition(
        key="unattended_registration_flag_days",
        value_type="int",
        label="Unattended registration flag (days)",
        group="Follow-ups",
        default=7,
        description="Days after registration with no appointment before flagging.",
    ),
    "noshow_limit": SettingDefinition(
        key="noshow_limit",
        value_type="int",
        label="No-show alert threshold",
        group="Appointments",
        default=3,
        description="No-show threshold before flagging patient appointments.",
    ),
    "slot_minutes_assessment": SettingDefinition(
        key="slot_minutes_assessment",
        value_type="int",
        label="Assessment slot duration (minutes)",
        group="Appointments",
        default=45,
        description="Default duration in minutes for assessment slots.",
    ),
    "slot_minutes_session": SettingDefinition(
        key="slot_minutes_session",
        value_type="int",
        label="Therapy session slot duration (minutes)",
        group="Appointments",
        default=45,
        description="Default duration in minutes for therapy session slots.",
    ),
    "slot_minutes_followup": SettingDefinition(
        key="slot_minutes_followup",
        value_type="int",
        label="Follow-up slot duration (minutes)",
        group="Appointments",
        default=20,
        description="Default duration in minutes for follow-up slots.",
    ),
    "slot_minutes_home_visit": SettingDefinition(
        key="slot_minutes_home_visit",
        value_type="int",
        label="Home visit slot duration (minutes)",
        group="Appointments",
        default=60,
        description="Default duration in minutes for home-visit slots.",
    ),
    "centre_hours": SettingDefinition(
        key="centre_hours",
        value_type="object",
        label="Centre operating hours",
        group="Appointments",
        default=CentreHoursValue().model_dump(),
        description="Per-weekday centre opening and closing times (HH:MM or null when closed).",
    ),
    "refund_policy": SettingDefinition(
        key="refund_policy",
        value_type="object",
        label="Refund policy",
        group="Money rules",
        default={"mode": "partial", "partial_percent": 100},
        description="Refund mode (full|partial|none) and partial_percent (0-100).",
    ),
    "quotation_valid_days": SettingDefinition(
        key="quotation_valid_days",
        value_type="int",
        label="Quotation validity (days)",
        group="Money rules",
        default=15,
        description="Default quotation validity in days.",
    ),
    "print_logo_document_id": SettingDefinition(
        key="print_logo_document_id",
        value_type="int|null",
        label="Print logo document ID",
        group="Printing",
        default=None,
        description="Document ID for the branch print logo, or null.",
    ),
    "print_letterhead_lines": SettingDefinition(
        key="print_letterhead_lines",
        value_type="list[str]",
        label="Letterhead lines",
        group="Printing",
        default=[],
        description="Header lines printed on receipts and clinical documents.",
    ),
    "print_prefix": SettingDefinition(
        key="print_prefix",
        value_type="str",
        label="Print document prefix",
        group="Printing",
        default="",
        description="Branch print prefix string.",
    ),
    "print_receipt_footer": SettingDefinition(
        key="print_receipt_footer",
        value_type="str",
        label="Receipt footer text",
        group="Printing",
        default="",
        description="Footer text printed on billing receipts.",
    ),
}


def validate_setting_value(key: str, value: Any) -> Any:
    """Validate a setting key and return normalized JSON-serializable value."""
    if key not in SETTINGS_REGISTRY:
        raise ValueError(f"Unknown setting key: {key!r}")
    if key == "episode_window_days":
        return _validate_non_negative_int(value, minimum=0)
    if key in {
        "noshow_limit",
        "quotation_valid_days",
        "unattended_registration_flag_days",
        "slot_minutes_assessment",
        "slot_minutes_session",
        "slot_minutes_followup",
        "slot_minutes_home_visit",
    }:
        return _validate_non_negative_int(value, minimum=1)
    if key == "refund_policy":
        return RefundPolicyValue.model_validate(value).model_dump()
    if key == "followup_weeks":
        return _validate_positive_int_list(value)
    if key == "centre_hours":
        return CentreHoursValue.model_validate(value).model_dump()
    if key == "print_logo_document_id":
        return _validate_nullable_int(value)
    if key == "print_letterhead_lines":
        return _validate_str_list(value)
    if key in {"print_prefix", "print_receipt_footer"}:
        return _validate_str(value)
    raise ValueError(f"Unhandled setting key: {key!r}")


def get_default_settings() -> dict[str, Any]:
    """Return a copy of all registered default setting key/value pairs."""
    return {k: deepcopy(v.default) for k, v in SETTINGS_REGISTRY.items()}


def get_setting(session: Session, branch_id: int, key: str) -> Any:
    """Return the persisted branch setting value or validated registry default."""
    if key not in SETTINGS_REGISTRY:
        raise ValueError(f"Unknown setting key: {key!r}")
    row = session.scalar(
        select(Setting).where(Setting.branch_id == branch_id, Setting.key == key)
    )
    if row is None:
        return deepcopy(SETTINGS_REGISTRY[key].default)
    return validate_setting_value(key, row.value_json)
