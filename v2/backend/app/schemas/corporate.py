"""Request schemas for Billing B-3 receivables, follow-ups, corporate accounts and consolidated invoices."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_email,
    validate_money_rupees,
    validate_phone_org,
    validate_whole_int,
)
from app.schemas.collections import AllocationIn

MONEY_INPUT = Decimal | int | str


class CorporateAccountRequest(StrictRequestModel):
    name: str
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    credit_period_days: int = 30
    status: Literal["active", "inactive"] = "active"

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=True, field_label="Name")
        assert cleaned is not None
        return cleaned

    @field_validator("contact_person")
    @classmethod
    def _v_contact(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=False, field_label="Contact person")

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return validate_phone_org(v, required=False) if v else None

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return validate_email(v, required=False) if v else None

    @field_validator("address")
    @classmethod
    def _v_address(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=2, max_length=500, allow_newlines=True, required=False, field_label="Address")

    @field_validator("credit_period_days", mode="before")
    @classmethod
    def _v_days(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=365, field_label="Credit period")


class CorporateRateRequest(StrictRequestModel):
    service_item_id: int = Field(ge=1, le=2_147_483_647)
    price_rupees: MONEY_INPUT
    effective_from: date
    effective_to: date | None = None

    @field_validator("price_rupees", mode="before")
    @classmethod
    def _v_price(cls, v: Any) -> Any:
        if isinstance(v, (bool, float)):
            raise ValueError("Rate must be given as text, for example 800 or 800.50.")
        validate_money_rupees(v, allow_zero=True, field_label="Rate")
        return v

    @model_validator(mode="after")
    def _v_dates(self) -> "CorporateRateRequest":
        if self.effective_from < date(2000, 1, 1) or self.effective_from > date(2100, 12, 31):
            raise ValueError("Start date must be between 2000-01-01 and 2100-12-31.")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("End date cannot be before the start date.")
        return self

    def price_paise(self) -> int:
        return validate_money_rupees(self.price_rupees, allow_zero=True, field_label="Rate")


class CorporatePaymentRequest(StrictRequestModel):
    amount_rupees: MONEY_INPUT
    method_value: str
    reference: str | None = None
    business_date: date | None = None
    allocations: list[AllocationIn] = Field(min_length=1, max_length=100)

    @field_validator("amount_rupees", mode="before")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        if isinstance(v, (bool, float)):
            raise ValueError("Amount must be given as text, for example 5000 or 5000.50.")
        validate_money_rupees(v, allow_zero=False, field_label="Amount")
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
        return validate_money_rupees(self.amount_rupees, allow_zero=False, field_label="Amount")


class ConsolidatedCreateRequest(StrictRequestModel):
    period_from: date
    period_to: date

    @model_validator(mode="after")
    def _v(self) -> "ConsolidatedCreateRequest":
        if self.period_to < self.period_from:
            raise ValueError("The end date cannot be before the start date.")
        if (self.period_to - self.period_from).days > 400:
            raise ValueError("Choose a period of at most 400 days.")
        return self


class FollowupCreateRequest(StrictRequestModel):
    invoice_id: int = Field(ge=1, le=2_147_483_647)
    channel: Literal["call", "visit", "message", "other"]
    outcome: str
    status: Literal["open", "promised", "paid", "escalated", "closed"] = "open"
    promised_on: date | None = None
    promised_rupees: MONEY_INPUT | None = None
    next_followup_on: date | None = None

    @field_validator("outcome")
    @classmethod
    def _v_outcome(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=3, max_length=500, allow_newlines=True, required=True, field_label="Outcome")
        assert cleaned is not None
        return cleaned

    @field_validator("promised_rupees", mode="before")
    @classmethod
    def _v_promised(cls, v: Any) -> Any:
        if v is None or v == "":
            return None
        if isinstance(v, (bool, float)):
            raise ValueError("Promised amount must be given as text, for example 1500.")
        validate_money_rupees(v, allow_zero=False, field_label="Promised amount")
        return v

    @model_validator(mode="after")
    def _v_shape(self) -> "FollowupCreateRequest":
        if self.status == "promised" and (self.promised_on is None or self.promised_rupees is None):
            raise ValueError("A promise needs the promised date and amount.")
        if self.status != "promised" and (self.promised_on is not None or self.promised_rupees is not None):
            raise ValueError("Promised date and amount belong only to a promise.")
        return self

    def promised_paise(self) -> int | None:
        if self.promised_rupees is None:
            return None
        return validate_money_rupees(self.promised_rupees, allow_zero=False, field_label="Promised amount")


class ConsolidatedPaymentRequest(StrictRequestModel):
    amount_rupees: MONEY_INPUT
    method_value: str
    reference: str | None = None
    business_date: date | None = None

    @field_validator("amount_rupees", mode="before")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        if isinstance(v, (bool, float)):
            raise ValueError("Amount must be given as text, for example 5000 or 5000.50.")
        validate_money_rupees(v, allow_zero=False, field_label="Amount")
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
        return validate_money_rupees(self.amount_rupees, allow_zero=False, field_label="Amount")


class ConsolidatedVoidRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=10, max_length=500, allow_newlines=True, required=True, field_label="Reason")
        assert cleaned is not None
        return cleaned
