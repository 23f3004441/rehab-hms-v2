"""Request schemas for Billing B-3 packages and memberships."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from app.core.validation import StrictRequestModel, clean_text, validate_money_rupees, validate_reason, validate_whole_int
from app.schemas.billing import ApproverIn
from app.validation_modules.billing import parse_percent_basis_points

MONEY_INPUT = Decimal | int | str
PackageKindIn = Literal["fixed_sessions", "monthly_membership", "quarterly_membership"]


class PackageUpsertRequest(StrictRequestModel):
    name: str
    kind: PackageKindIn
    price_rupees: MONEY_INPUT
    sessions_count: int | None = None
    sessions_per_period: int | None = None
    valid_days: int | None = None
    department_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    service_ids: list[int] = Field(min_length=1, max_length=30)
    tax_enabled: bool = False
    tax_percent: str | None = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        cleaned = clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=True, field_label="Package name")
        assert cleaned is not None
        return cleaned

    @field_validator("price_rupees", mode="before")
    @classmethod
    def _v_price(cls, v: Any) -> Any:
        if isinstance(v, (bool, float)):
            raise ValueError("Price must be given as text, for example 4000 or 4000.50.")
        validate_money_rupees(v, allow_zero=False, field_label="Price")
        return v

    @field_validator("sessions_count", "sessions_per_period", "valid_days", mode="before")
    @classmethod
    def _v_ints(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        return validate_whole_int(v, minimum=1, maximum=3650, field_label="Number")

    @model_validator(mode="after")
    def _v_shape(self) -> "PackageUpsertRequest":
        if self.kind == "fixed_sessions":
            if self.sessions_count is None or self.valid_days is None:
                raise ValueError("A fixed package needs the number of sessions and the validity in days.")
            if self.sessions_per_period is not None:
                raise ValueError("Sessions per period applies only to memberships.")
        else:
            if self.sessions_per_period is None:
                raise ValueError("A membership needs the number of sessions allowed in each period.")
            if self.sessions_count is not None or self.valid_days is not None:
                raise ValueError("A membership's length is set by its period.")
        if len(set(self.service_ids)) != len(self.service_ids):
            raise ValueError("A service is listed twice.")
        return self

    def price_paise(self) -> int:
        return validate_money_rupees(self.price_rupees, allow_zero=False, field_label="Price")

    def tax_basis_points(self) -> int:
        if not self.tax_enabled:
            return 0
        if self.tax_percent is None or not str(self.tax_percent).strip():
            raise ValueError("Enter the tax percentage.")
        return parse_percent_basis_points(self.tax_percent, field_label="Tax percent")


class PackageSaleRequest(StrictRequestModel):
    patient_id: int = Field(ge=1, le=2_147_483_647)
    package_id: int = Field(ge=1, le=2_147_483_647)
    issue: bool = False


class ReverseUseRequest(StrictRequestModel):
    reason: str
    approver: ApproverIn | None = None

    @field_validator("reason")
    @classmethod
    def _v(cls, v: str) -> str:
        cleaned = validate_reason(v, min_length=10, max_length=500, required=True)
        assert cleaned is not None
        return cleaned


class RefundUnusedRequest(ReverseUseRequest):
    method_value: str = "Cash"
