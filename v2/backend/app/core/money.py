"""Canonical money helpers for HosPAI Rehab v2 (integer paise only, never floats)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.core.validation import validate_money_rupees


def require_int_paise(paise: Any, *, allow_negative: bool = True) -> int:
    """Validate that `paise` is an exact int (rejecting bool and float)."""
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise ValueError("Money amount must be integer paise (floats and booleans are not allowed).")
    if not allow_negative and paise < 0:
        raise ValueError("Money amount cannot be negative.")
    return paise


def paise_to_rupees_decimal(paise: int) -> Decimal:
    """Convert integer paise to an exact two-decimal Decimal in rupees."""
    p = require_int_paise(paise)
    return Decimal(p) / Decimal(100)


def format_paise_plain(paise: int) -> str:
    """Format integer paise as a plain two-decimal rupee string (e.g. '1234.56')."""
    p = require_int_paise(paise)
    sign = "-" if p < 0 else ""
    abs_p = abs(p)
    whole, rem = divmod(abs_p, 100)
    return f"{sign}{whole}.{rem:02d}"


def _group_indian_digits(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    head = digits[:-3]
    tail = digits[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        pairs.append(head[-2:])
        head = head[:-2]
    if head:
        pairs.append(head)
    pairs.reverse()
    return ",".join(pairs) + "," + tail


def format_money(paise: int, *, symbol: str = "Rs. ") -> str:
    """Format integer paise as Indian-grouped rupees with two decimals (e.g. 'Rs. 1,23,456.78')."""
    p = require_int_paise(paise)
    sign = "-" if p < 0 else ""
    abs_p = abs(p)
    whole, rem = divmod(abs_p, 100)
    grouped = _group_indian_digits(str(whole))
    return f"{sign}{symbol}{grouped}.{rem:02d}"


def rupees_to_paise(raw: Any, *, allow_zero: bool = True, field_label: str = "Amount") -> int:
    """Parse rupees input (str, int, or Decimal; never float/bool) into integer paise."""
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{field_label} must be provided as text, int, or Decimal (never float).")
    return validate_money_rupees(raw, allow_zero=allow_zero, field_label=field_label)
