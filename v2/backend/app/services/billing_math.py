"""Pure integer-paise invoice maths shared by billing_service and billing_interface (no floats)."""
from __future__ import annotations

from dataclasses import dataclass


def round_half_up_div(numerator: int, denominator: int) -> int:
    """Return numerator / denominator rounded half up for non-negative integers."""
    if numerator < 0 or denominator <= 0:
        raise ValueError("round_half_up_div needs numerator >= 0 and denominator > 0.")
    return (numerator * 2 + denominator) // (denominator * 2)


@dataclass(frozen=True)
class LineAmounts:
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    total_paise: int


def percent_discount_paise(gross_paise: int, basis_points: int) -> int:
    return round_half_up_div(gross_paise * basis_points, 10_000)


def compute_line(qty: int, unit_price_paise: int, tax_basis_points: int, discount_paise: int = 0) -> LineAmounts:
    """Gross, discount, tax (on the discounted amount, rounded half up) and line total, all in paise."""
    if qty < 1 or unit_price_paise < 0 or tax_basis_points < 0 or discount_paise < 0:
        raise ValueError("Invalid line amounts.")
    gross = qty * unit_price_paise
    if discount_paise > gross:
        raise ValueError("Discount cannot be more than the line amount.")
    taxable = gross - discount_paise
    tax = round_half_up_div(taxable * tax_basis_points, 10_000)
    return LineAmounts(gross, discount_paise, taxable, tax, taxable + tax)


def discount_needs_approval(discount_paise: int, gross_paise: int, threshold_percent: int) -> bool:
    """True when a discount is above the threshold percent (a threshold of 0 means every discount)."""
    if discount_paise <= 0:
        return False
    return discount_paise * 100 > threshold_percent * gross_paise
