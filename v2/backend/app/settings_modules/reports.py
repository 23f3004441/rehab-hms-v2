"""Reports and MIS settings (DB-2A)."""
from __future__ import annotations

from typing import Any

from app.core.settings_registry import SettingDefinition
from app.core.validation import validate_whole_int

_ABSENCE_FLAG_CHOICES = (7, 15, 30)


def _validate_absence_flag_days(value: Any) -> int:
    days = validate_whole_int(value, minimum=1, maximum=365, field_label="Absence flag days")
    if days not in _ABSENCE_FLAG_CHOICES:
        raise ValueError("Absence flag days must be 7, 15, or 30.")
    return days


SETTINGS: tuple[SettingDefinition, ...] = (
    SettingDefinition(
        key="absence_flag_days",
        value_type="int",
        label="Patient absence flag (days)",
        group="Reports",
        default=15,
        description="Days without a visit before an active patient is flagged as absent (7, 15, or 30).",
        validator=_validate_absence_flag_days,
    ),
)
