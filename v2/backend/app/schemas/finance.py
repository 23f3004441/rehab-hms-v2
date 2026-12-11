"""Request schemas for Billing B-4: expenses, payables, day close."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import Field, field_validator

from app.core.validation import StrictRequestModel, clean_text, validate_money_rupees, validate_reason
from app.schemas.billing import ApproverIn

MONEY_INPUT = Decimal | int | str
EXPENSE_KINDS = ("salary", "consultant", "rent", "utilities", "equipment", "consumables", "administrative", "software", "marketing", "reimbursement", "other")


def _paise(v: Any, label: str, allow_zero: bool = False) -> int:
    if isinstance(v, (bool, float)):
        raise ValueError(f"{label} must be given as text, for example 1500 or 1500.50.")
    return validate_money_rupees(v, allow_zero=allow_zero, field_label=label)


def _text(v: str | None, label: str, *, max_length: int = 200, required: bool = True) -> str | None:
    return clean_text(v, min_length=1, max_length=max_length, allow_newlines=False, required=required, field_label=label)


class CategoryCreateRequest(StrictRequestModel):
    name: str
    kind: str = "other"

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        cleaned = _text(v, "Category name", max_length=100)
        assert cleaned is not None
        return cleaned

    @field_validator("kind")
    @classmethod
    def _v_kind(cls, v: str) -> str:
        if v not in EXPENSE_KINDS:
            raise ValueError("Pick a category type from the list.")
        return v


class ExpenseBody(StrictRequestModel):
    expense_date: date
    category_id: int = Field(ge=1, le=2_147_483_647)
    payee_name: str
    description: str
    amount_rupees: MONEY_INPUT
    bill_reference: str | None = None
    due_date: date | None = None
    department_id: int | None = Field(default=None, ge=1, le=2_147_483_647)

    @field_validator("payee_name")
    @classmethod
    def _v_payee(cls, v: str) -> str:
        cleaned = _text(v, "Vendor or payee", max_length=200)
        assert cleaned is not None
        return cleaned

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=3, max_length=500, allow_newlines=True, required=True, field_label="Description")
        assert cleaned is not None
        return cleaned

    @field_validator("bill_reference")
    @classmethod
    def _v_bill(cls, v: str | None) -> str | None:
        return _text(v, "Bill or invoice number", max_length=100, required=False)

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _paise(v, "Amount")
        return v

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Amount")


class ApprovalRequest(StrictRequestModel):
    approver: ApproverIn | None = None


class CancelRequest(StrictRequestModel):
    reason: str
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=10, max_length=500, required=True)
        assert cleaned is not None
        return cleaned


class ExpensePaymentRequest(StrictRequestModel):
    amount_rupees: MONEY_INPUT
    method_value: str
    reference: str | None = None
    business_date: date | None = None

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _paise(v, "Payment amount")
        return v

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        cleaned = _text(v, "Payment mode", max_length=100)
        assert cleaned is not None
        return cleaned

    @field_validator("reference")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return _text(v, "Reference", max_length=100, required=False)

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Payment amount")


class DayCloseRequest(StrictRequestModel):
    business_date: date
    opening_cash_rupees: MONEY_INPUT | None = None
    counted: dict[str, MONEY_INPUT]
    reason: str | None = None

    @field_validator("opening_cash_rupees")
    @classmethod
    def _v_open(cls, v: Any) -> Any:
        if v not in (None, ""):
            _paise(v, "Opening cash", allow_zero=True)
        return v

    @field_validator("counted")
    @classmethod
    def _v_counted(cls, v: dict) -> dict:
        for mode, amount in v.items():
            _paise(amount, f"Counted amount for {mode}", allow_zero=True)
        return v

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=500, allow_newlines=True, required=False, field_label="Reason")

    def counted_paise(self) -> dict[str, int]:
        return {m: _paise(a, f"Counted amount for {m}", allow_zero=True) for m, a in self.counted.items()}

    def opening_paise(self) -> int | None:
        if self.opening_cash_rupees in (None, ""):
            return None
        return _paise(self.opening_cash_rupees, "Opening cash", allow_zero=True)


class ReopenRequest(StrictRequestModel):
    reason: str
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=10, max_length=500, required=True)
        assert cleaned is not None
        return cleaned
