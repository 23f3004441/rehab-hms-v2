"""Canonical setting definitions, types, labels, groups, validation, and defaults for v2."""
from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.validation import clean_text, validate_whole_int
from app.models.foundation import Setting

_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class RefundPolicyValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["full", "partial", "none"]
    partial_percent: int = Field(ge=0, le=100)

    @field_validator("partial_percent", mode="before")
    @classmethod
    def _v_pct(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=100, field_label="Partial percent")


class DayHoursValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    open: str | None = None
    close: str | None = None

    @field_validator("open", "close")
    @classmethod
    def _validate_hhmm(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Time must be HH:MM in 24-hour format (00:00 to 23:59).")
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _TIME_RE.match(cleaned):
            raise ValueError("Time must be HH:MM in 24-hour format (00:00 to 23:59).")
        return cleaned

    @model_validator(mode="after")
    def _validate_order(self) -> "DayHoursValue":
        if (self.open is None) != (self.close is None):
            raise ValueError("Both open and close times must be set, or tick Closed.")
        if self.open is not None and self.close is not None and self.close <= self.open:
            raise ValueError("Closing time must be after opening time.")
        return self


class CentreHoursValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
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
    validator: Callable[[Any], Any] | None = field(default=None, repr=False, compare=False)


def _validate_non_negative_int(value: Any, *, minimum: int = 0, maximum: int = 3650) -> int:
    return validate_whole_int(value, minimum=minimum, maximum=maximum, field_label="Setting value")


def _validate_positive_int_list(value: Any) -> list[int]:
    if not isinstance(value, list) or len(value) > 20:
        raise ValueError("Expected list of up to 20 positive integers")
    return [validate_whole_int(v, minimum=1, maximum=104, field_label="Week") for v in value]


def _validate_str_list(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise ValueError("Expected list of up to 20 text lines")
    out: list[str] = []
    for item in value:
        cleaned = clean_text(item, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Line")
        assert cleaned is not None
        out.append(cleaned)
    return out


def _validate_nullable_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return validate_whole_int(value, minimum=1, field_label="Document ID")


def _validate_str(value: Any) -> str:
    cleaned = clean_text(value, min_length=0, max_length=200, allow_newlines=False, required=False, field_label="Text")
    return cleaned or ""


SETTINGS_REGISTRY: dict[str, SettingDefinition] = {
    "episode_window_days": SettingDefinition(
        key="episode_window_days",
        value_type="int",
        label="Episode reopen window (days)",
        group="Follow-ups",
        default=30,
        description="Days within which a returning patient reopens the previous episode (0 means every return opens a new episode).",
        validator=lambda v: _validate_non_negative_int(v, minimum=0),
    ),
    "followup_weeks": SettingDefinition(
        key="followup_weeks",
        value_type="list[int]",
        label="Follow-up weeks",
        group="Follow-ups",
        default=[2, 6],
        description="Post-discharge follow-up schedule in weeks.",
        validator=_validate_positive_int_list,
    ),
    "unattended_registration_flag_days": SettingDefinition(
        key="unattended_registration_flag_days",
        value_type="int",
        label="Unattended registration flag (days)",
        group="Follow-ups",
        default=7,
        description="Days after registration with no appointment before flagging.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "noshow_limit": SettingDefinition(
        key="noshow_limit",
        value_type="int",
        label="No-show alert threshold",
        group="Appointments",
        default=3,
        description="No-show threshold before flagging patient appointments.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "slot_minutes_assessment": SettingDefinition(
        key="slot_minutes_assessment",
        value_type="int",
        label="Assessment slot duration (minutes)",
        group="Appointments",
        default=45,
        description="Default duration in minutes for assessment slots.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "slot_minutes_session": SettingDefinition(
        key="slot_minutes_session",
        value_type="int",
        label="Therapy session slot duration (minutes)",
        group="Appointments",
        default=45,
        description="Default duration in minutes for therapy session slots.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "slot_minutes_followup": SettingDefinition(
        key="slot_minutes_followup",
        value_type="int",
        label="Follow-up slot duration (minutes)",
        group="Appointments",
        default=20,
        description="Default duration in minutes for follow-up slots.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "slot_minutes_home_visit": SettingDefinition(
        key="slot_minutes_home_visit",
        value_type="int",
        label="Home visit slot duration (minutes)",
        group="Appointments",
        default=60,
        description="Default duration in minutes for home-visit slots.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "calendar_grid_minutes": SettingDefinition(
        key="calendar_grid_minutes",
        value_type="int",
        label="Calendar grid interval (minutes)",
        group="Appointments",
        default=15,
        description="Slot start alignment grid in minutes (5 to 60).",
        validator=lambda v: _validate_non_negative_int(v, minimum=5, maximum=60),
    ),
    "booking_horizon_days": SettingDefinition(
        key="booking_horizon_days",
        value_type="int",
        label="Booking horizon (days)",
        group="Appointments",
        default=90,
        description="Maximum days ahead appointments can be booked (7 to 365).",
        validator=lambda v: _validate_non_negative_int(v, minimum=7, maximum=365),
    ),
    "centre_hours": SettingDefinition(
        key="centre_hours",
        value_type="object",
        label="Centre operating hours",
        group="Appointments",
        default=CentreHoursValue().model_dump(),
        description="Per-weekday centre opening and closing times (HH:MM or null when closed).",
        validator=lambda v: CentreHoursValue.model_validate(v).model_dump(),
    ),
    "refund_policy": SettingDefinition(
        key="refund_policy",
        value_type="object",
        label="Refund policy",
        group="Money rules",
        default={"mode": "partial", "partial_percent": 100},
        description="Refund mode (full|partial|none) and partial_percent (0-100).",
        validator=lambda v: RefundPolicyValue.model_validate(v).model_dump(),
    ),
    "quotation_valid_days": SettingDefinition(
        key="quotation_valid_days",
        value_type="int",
        label="Quotation validity (days)",
        group="Money rules",
        default=15,
        description="Default quotation validity in days.",
        validator=lambda v: _validate_non_negative_int(v, minimum=1),
    ),
    "print_logo_document_id": SettingDefinition(
        key="print_logo_document_id",
        value_type="int|null",
        label="Print logo document ID",
        group="Printing",
        default=None,
        description="Document ID for the branch print logo, or null.",
        validator=_validate_nullable_int,
    ),
    "print_letterhead_lines": SettingDefinition(
        key="print_letterhead_lines",
        value_type="list[str]",
        label="Letterhead lines",
        group="Printing",
        default=[],
        description="Header lines printed on receipts and clinical documents.",
        validator=_validate_str_list,
    ),
    "print_prefix": SettingDefinition(
        key="print_prefix",
        value_type="str",
        label="Print document prefix",
        group="Printing",
        default="",
        description="Branch print prefix string.",
        validator=_validate_str,
    ),
    "print_receipt_footer": SettingDefinition(
        key="print_receipt_footer",
        value_type="str",
        label="Receipt footer text",
        group="Printing",
        default="",
        description="Footer text printed on billing receipts.",
        validator=_validate_str,
    ),
}


def register_setting(
    definition: SettingDefinition,
    *,
    allow_override: bool = False,
    target_registry: dict[str, SettingDefinition] | None = None,
) -> None:
    """Register one module setting definition and its validator."""
    reg = SETTINGS_REGISTRY if target_registry is None else target_registry
    if not allow_override and definition.key in reg:
        raise ValueError(f"Duplicate setting key: {definition.key!r}")
    if definition.validator is None:
        raise ValueError(f"Setting {definition.key!r} must define a validator")
    reg[definition.key] = definition


def register_settings(
    definitions: Iterable[SettingDefinition],
    *,
    allow_override: bool = False,
    target_registry: dict[str, SettingDefinition] | None = None,
) -> list[str]:
    """Register multiple setting definitions for a module."""
    keys: list[str] = []
    for defn in definitions:
        register_setting(defn, allow_override=allow_override, target_registry=target_registry)
        keys.append(defn.key)
    return keys


def discover_module_settings(
    package_name: str = "app.settings_modules",
    package_path: Iterable[str] | None = None,
    *,
    target_registry: dict[str, SettingDefinition] | None = None,
) -> list[str]:
    """Auto-discover per-module settings files exposing SETTINGS or register_settings."""
    if package_path is None:
        try:
            pkg = importlib.import_module(package_name)
        except ModuleNotFoundError:
            return []
        search_paths = list(getattr(pkg, "__path__", []))
    else:
        search_paths = list(package_path)

    keys: list[str] = []
    modules = sorted(
        (info for info in pkgutil.iter_modules(search_paths) if not info.name.startswith("_")),
        key=lambda info: info.name,
    )
    for info in modules:
        mod = importlib.import_module(f"{package_name}.{info.name}")
        defs = getattr(mod, "SETTINGS", None)
        if defs is not None:
            keys.extend(register_settings(defs, allow_override=True, target_registry=target_registry))
        reg_fn = getattr(mod, "register_settings", None)
        if callable(reg_fn):
            reg_fn(lambda d: register_setting(d, allow_override=True, target_registry=target_registry))
    return keys


def validate_setting_value(key: str, value: Any) -> Any:
    """Validate a setting key and return normalized JSON-serializable value."""
    if key not in SETTINGS_REGISTRY:
        raise ValueError(f"Unknown setting key: {key!r}")
    defn = SETTINGS_REGISTRY[key]
    if defn.validator is None:
        raise ValueError(f"Unhandled setting key: {key!r}")
    return defn.validator(value)


discover_module_settings()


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
