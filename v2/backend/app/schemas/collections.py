"""Request schemas for Billing B-2 (payments, advances, reversals, waivers, refunds, registration fee, manual lines)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from app.core.validation import StrictRequestModel, clean_text, validate_money_rupees, validate_reason
from app.schemas.billing import ApproverIn
from app.validation_modules.billing import parse_percent_basis_points

MONEY_INPUT = Decimal | int | str


def _paise(v: Any, label: str) -> int:
    if isinstance(v, (bool, float)):
        raise ValueError(f"{label} must be given as text, for example 1500 or 1500.50.")
    return validate_money_rupees(v, allow_zero=False, field_label=label)


def _reason(v: str, min_length: int = 10) -> str:
    cleaned = validate_reason(v, min_length=min_length, max_length=500, required=True)
    assert cleaned is not None
    return cleaned


class AllocationIn(StrictRequestModel):
    invoice_id: int = Field(ge=1, le=2_147_483_647)
    amount_rupees: MONEY_INPUT

    @field_validator("amount_rupees")
    @classmethod
    def _v(cls, v: Any) -> Any:
        _paise(v, "Allocated amount")
        return v

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Allocated amount")


class PaymentCreateRequest(StrictRequestModel):
    patient_id: int = Field(ge=1, le=2_147_483_647)
    kind: Literal["payment", "advance_deposit"] = "payment"
    amount_rupees: MONEY_INPUT
    method_value: str
    reference: str | None = None
    business_date: date | None = None
    allocations: list[AllocationIn] = Field(default_factory=list, max_length=50)

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _paise(v, "Amount")
        return v

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Payment mode")
        assert cleaned is not None
        return cleaned

    @field_validator("reference")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Reference")

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Amount")


class ApplyAdvanceRequest(StrictRequestModel):
    payment_id: int = Field(ge=1, le=2_147_483_647)
    amount_rupees: MONEY_INPUT

    @field_validator("amount_rupees")
    @classmethod
    def _v(cls, v: Any) -> Any:
        _paise(v, "Amount")
        return v

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Amount")


class PaymentReverseRequest(StrictRequestModel):
    reason: str
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v(cls, v: str) -> str:
        return _reason(v)


class WaiverRequest(StrictRequestModel):
    amount_rupees: MONEY_INPUT
    reason_value: str
    note: str | None = None
    approver: ApproverIn | None = None

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _paise(v, "Waiver amount")
        return v

    @field_validator("reason_value")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Reason")
        assert cleaned is not None
        return cleaned

    @field_validator("note")
    @classmethod
    def _v_note(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=500, allow_newlines=True, required=False, field_label="Note")

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Waiver amount")


class RefundRequestCreate(StrictRequestModel):
    payment_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    credit_note_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    amount_rupees: MONEY_INPUT
    reason: str
    method_value: str

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _paise(v, "Refund amount")
        return v

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _reason(v)

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Refund mode")
        assert cleaned is not None
        return cleaned

    @model_validator(mode="after")
    def _v_one(self) -> "RefundRequestCreate":
        if (self.payment_id is None) == (self.credit_note_id is None):
            raise ValueError("Choose either a payment or a credit note to refund.")
        return self

    def amount_paise(self) -> int:
        return _paise(self.amount_rupees, "Refund amount")


class RefundDecisionRequest(StrictRequestModel):
    decision: Literal["approve", "reject"]
    reject_reason: str | None = None
    approver: ApproverIn | None = None

    @model_validator(mode="after")
    def _v(self) -> "RefundDecisionRequest":
        if self.decision == "reject":
            self.reject_reason = _reason(self.reject_reason or "", min_length=3)
        return self


class RefundProcessRequest(StrictRequestModel):
    method_value: str
    reference: str | None = None

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Refund mode")
        assert cleaned is not None
        return cleaned

    @field_validator("reference")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Reference")


class RegistrationPaymentIn(StrictRequestModel):
    method_value: str
    reference: str | None = None

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Payment mode")
        assert cleaned is not None
        return cleaned

    @field_validator("reference")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Reference")


class RegistrationWaiverIn(StrictRequestModel):
    reason_value: str
    note: str | None = None
    approver: ApproverIn | None = None

    @field_validator("reason_value")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Reason")
        assert cleaned is not None
        return cleaned

    @field_validator("note")
    @classmethod
    def _v_note(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=500, allow_newlines=True, required=False, field_label="Note")


class RegistrationFeeRequest(StrictRequestModel):
    action: Literal["collect", "bill", "waive"]
    payment: RegistrationPaymentIn | None = None
    waiver: RegistrationWaiverIn | None = None

    @model_validator(mode="after")
    def _v(self) -> "RegistrationFeeRequest":
        if self.action == "collect" and self.payment is None:
            raise ValueError("Choose how the fee was paid.")
        if self.action == "waive" and self.waiver is None:
            raise ValueError("Give a reason for the waiver.")
        return self


class ManualLineRequest(StrictRequestModel):
    description: str
    qty: int = Field(ge=1, le=100)
    rate_rupees: MONEY_INPUT
    department_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    reason: str
    tax_percent: str | None = None

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=True, field_label="Description")
        assert cleaned is not None
        return cleaned

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _reason(v, min_length=3)

    @field_validator("rate_rupees")
    @classmethod
    def _v_rate(cls, v: Any) -> Any:
        _paise(v, "Rate")
        return v

    def rate_paise(self) -> int:
        return _paise(self.rate_rupees, "Rate")

    def tax_basis_points(self) -> int:
        if self.tax_percent is None or not str(self.tax_percent).strip():
            return 0
        return parse_percent_basis_points(self.tax_percent, field_label="Tax percent")
