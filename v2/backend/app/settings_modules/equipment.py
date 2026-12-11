"""Equipment maintenance settings (DB-2B)."""
from __future__ import annotations

from typing import Any

from app.core.settings_registry import SettingDefinition
from app.core.validation import validate_whole_int


def _validate_due_soon_days(value: Any) -> int:
    return validate_whole_int(value, minimum=1, maximum=365, field_label="Equipment service warning days")


SETTINGS: tuple[SettingDefinition, ...] = (
    SettingDefinition(
        key="equipment_due_soon_days",
        value_type="int",
        label="Equipment service warning (days)",
        group="Inventory",
        default=14,
        description="Equipment whose next service is due within this many days is listed as due soon.",
        validator=_validate_due_soon_days,
    ),
)
