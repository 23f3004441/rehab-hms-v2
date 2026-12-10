"""Finance settings (DB-2A): discounts, refunds, package revenue recognition, registration fee."""
from __future__ import annotations

from typing import Any

from app.core.settings_registry import SettingDefinition
from app.core.validation import validate_whole_int

_REVENUE_RECOGNITION = ("on_delivery", "on_collection")


def _validate_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError("Value must be true or false.")


def _validate_threshold_percent(value: Any) -> int:
    return validate_whole_int(value, minimum=0, maximum=100, field_label="Discount threshold percent")


def _validate_revenue_recognition(value: Any) -> str:
    if value not in _REVENUE_RECOGNITION:
        raise ValueError("Value must be on_delivery or on_collection.")
    return value


SETTINGS: tuple[SettingDefinition, ...] = (
    SettingDefinition(
        key="discount_approval_threshold_percent",
        value_type="int",
        label="Discount approval threshold (%)",
        group="Money rules",
        default=0,
        description="Discounts up to this percent need no approver. 0 means every discount needs an approver.",
        validator=_validate_threshold_percent,
    ),
    SettingDefinition(
        key="refund_requires_approval",
        value_type="bool",
        label="Refunds need approval",
        group="Money rules",
        default=True,
        description="When on, every refund needs an approver.",
        validator=_validate_bool,
    ),
    SettingDefinition(
        key="package_revenue_recognition",
        value_type="str",
        label="Package revenue recognition",
        group="Money rules",
        default="on_delivery",
        description="Recognise package revenue when sessions are delivered (on_delivery) or when payment is collected (on_collection).",
        validator=_validate_revenue_recognition,
    ),
    SettingDefinition(
        key="registration_fee_blocks_booking",
        value_type="bool",
        label="Unpaid registration fee blocks booking",
        group="Money rules",
        default=False,
        description="When on, an unpaid registration fee stops appointment booking.",
        validator=_validate_bool,
    ),
)
