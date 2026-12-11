"""Request schemas for Billing B-1 (service and rate master, invoices, credit notes)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_money_rupees,
    validate_reason,
    validate_whole_int,
)
from app.validation_modules.billing import parse_percent_basis_points

MONEY_INPUT = Decimal | int | str


def _rupees_to_paise(v: Any, label: str, *, allow_zero: bool) -> int:
    if isinstance(v, (bool, float)):
        raise ValueError(f"{label} must be given as text, for example 1500 or 1500.50.")
    return validate_money_rupees(v, allow_zero=allow_zero, field_label=label)


class ApproverIn(StrictRequestModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class DiscountIn(StrictRequestModel):
    type: Literal["percent", "fixed"]
    percent: str | None = None
    amount_rupees: MONEY_INPUT | None = None
    reason_value: str

    @field_validator("reason_value")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Discount reason")
        assert cleaned is not None
        return cleaned

    @model_validator(mode="after")
    def _v_shape(self) -> "DiscountIn":
        if self.type == "percent":
            if self.percent is None or self.amount_rupees is not None:
                raise ValueError("Enter a discount percentage only.")
            parse_percent_basis_points(self.percent)
        else:
            if self.amount_rupees is None or self.percent is not None:
                raise ValueError("Enter a discount amount only.")
            _rupees_to_paise(self.amount_rupees, "Discount amount", allow_zero=False)
        return self

    def basis_points(self) -> int:
        return parse_percent_basis_points(self.percent)

    def fixed_paise(self) -> int:
        return _rupees_to_paise(self.amount_rupees, "Discount amount", allow_zero=False)


class BillItemIn(StrictRequestModel):
    source_type: Literal["registration", "consultation", "session"]
    source_id: int = Field(ge=1, le=2_147_483_647)
    discount: DiscountIn | None = None


class InvoicePreviewRequest(StrictRequestModel):
    patient_id: int = Field(ge=1, le=2_147_483_647)
    items: list[BillItemIn] = Field(min_length=1, max_length=50)
    bill_to: Literal["patient", "corporate"] | None = None


class InvoiceCreateRequest(InvoicePreviewRequest):
    approver: ApproverIn | None = None


class InvoiceIssueRequest(StrictRequestModel):
    due_date: date | None = None


class InvoiceVoidRequest(StrictRequestModel):
    reason: str
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=10, max_length=500, required=True)
        assert cleaned is not None
        return cleaned


class CreditNoteCreateRequest(StrictRequestModel):
    amount_rupees: MONEY_INPUT
    kind: Literal["adjustment", "cancelled_service", "correction"]
    reason: str
    invoice_line_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=10, max_length=500, required=True)
        assert cleaned is not None
        return cleaned

    @field_validator("amount_rupees")
    @classmethod
    def _v_amount(cls, v: Any) -> Any:
        _rupees_to_paise(v, "Credit amount", allow_zero=False)
        return v

    def amount_paise(self) -> int:
        return _rupees_to_paise(self.amount_rupees, "Credit amount", allow_zero=False)


class ServiceUpsertRequest(StrictRequestModel):
    name: str
    kind: Literal["registration", "consultation", "follow_up", "session", "home_visit_travel", "bed_day", "other"]
    pricing: Literal["one_time", "per_visit", "per_session", "per_km", "flat"]
    price_rupees: MONEY_INPUT
    category_value: str | None = None
    department_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    description: str | None = None
    session_minutes: int | None = None
    ward_type_value: str | None = None
    tax_enabled: bool = False
    tax_percent: str | None = None
    effective_from: date | None = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=True, field_label="Service name")
        assert cleaned is not None
        return cleaned

    @field_validator("category_value", "ward_type_value")
    @classmethod
    def _v_short(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Value")

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=1000, allow_newlines=True, required=False, field_label="Description")

    @field_validator("session_minutes", mode="before")
    @classmethod
    def _v_minutes(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        return validate_whole_int(v, minimum=1, maximum=600, field_label="Session minutes")

    @field_validator("price_rupees")
    @classmethod
    def _v_price(cls, v: Any) -> Any:
        _rupees_to_paise(v, "Price", allow_zero=True)
        return v

    def price_paise(self) -> int:
        return _rupees_to_paise(self.price_rupees, "Price", allow_zero=True)

    def tax_basis_points(self) -> int:
        if not self.tax_enabled:
            return 0
        if self.tax_percent is None or not str(self.tax_percent).strip():
            raise ValueError("Enter the tax percentage.")
        return parse_percent_basis_points(self.tax_percent, field_label="Tax percent")


class RateCreateRequest(StrictRequestModel):
    price_rupees: MONEY_INPUT
    effective_from: date
    effective_to: date | None = None
    branch_scoped: bool = False
    department_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    therapist_staff_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=3, max_length=500, required=True)
        assert cleaned is not None
        return cleaned

    @field_validator("price_rupees")
    @classmethod
    def _v_price(cls, v: Any) -> Any:
        _rupees_to_paise(v, "Rate", allow_zero=True)
        return v

    @model_validator(mode="after")
    def _v_dates(self) -> "RateCreateRequest":
        if self.effective_from < date(2000, 1, 1) or self.effective_from > date(2100, 12, 31):
            raise ValueError("Start date must be between 2000-01-01 and 2100-12-31.")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("End date cannot be before the start date.")
        return self

    def price_paise(self) -> int:
        return _rupees_to_paise(self.price_rupees, "Rate", allow_zero=True)
