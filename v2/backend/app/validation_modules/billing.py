"""Billing validation rules (B-1): discount percent, billing quantity, rate and service fields."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.validation import validate_whole_int


def parse_percent_basis_points(raw: Any, *, field_label: str = "Discount percent") -> int:
    """Parse a percent such as '12.5' into basis points (1250). Never accepts float or bool."""
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{field_label} must be provided as text or a whole number.")
    text = str(raw).strip()
    if not text:
        raise ValueError(f"{field_label} is required.")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"{field_label} must be a number such as 10 or 12.5.") from exc
    if not value.is_finite() or value <= 0 or value > 100:
        raise ValueError(f"{field_label} must be above 0 and at most 100.")
    if value != value.quantize(Decimal("0.01")):
        raise ValueError(f"{field_label} can have at most 2 decimal places.")
    return int((value * 100).to_integral_value())


RULES = {
    "billing_discount_percent": (
        lambda v: parse_percent_basis_points(v),
        {
            "kind": "decimal",
            "min": 0.01,
            "max": 100,
            "decimals": 2,
            "allow_zero": False,
            "max_length": 6,
            "pattern": r"^[0-9]+(?:\.[0-9]{1,2})?$",
            "html_type": "text",
            "input_mode": "decimal",
            "filter_mode": "money",
            "message": "Enter a percentage above 0 and up to 100 with at most 2 decimal places.",
        },
    ),
    "billing_qty": (
        lambda v: validate_whole_int(v, minimum=1, maximum=100, field_label="Quantity"),
        {
            "kind": "integer",
            "min": 1,
            "max": 100,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 1 and 100.",
        },
    ),
    "billing_session_minutes": (
        lambda v: validate_whole_int(v, minimum=1, maximum=600, field_label="Session minutes"),
        {
            "kind": "integer",
            "min": 1,
            "max": 600,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number of minutes between 1 and 600.",
        },
    ),
}
