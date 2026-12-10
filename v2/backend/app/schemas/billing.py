"""Pydantic request and response schemas for the Billing module."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_due_date,
    validate_reason,
    validate_whole_int,
)
from app.models.enums import (
    InvoiceKind,
    InvoiceSourceType,
    InvoiceStatus,
    PaymentKind,
    PaymentStatus,
)
from app.schemas.admin import paise_to_rupees_str, resolve_paise
from app.schemas.patients import OptionItemOut


def resolve_money_input(
    *,
    paise: int | None,
    rupees: Decimal | int | str | None,
    field_label: str = "amount",
    allow_zero: bool = False,
    required: bool = True,
) -> int | None:
    """Resolve paise or rupees input and enforce positive check when allow_zero=False."""
    val = resolve_paise(paise=paise, rupees=rupees, field_label=field_label, required=required)
    if val is not None and not allow_zero and val <= 0:
        raise ValueError(f"{field_label} must be greater than zero.")
    return val


class BillingServiceItemOut(BaseModel):
    id: int
    code: str
    name: str
    kind: str
    pricing: str
    price_paise: int
    price_rupees: str
    tax_enabled: bool
    tax_basis_points: int


class BillingOptionsOut(BaseModel):
    payment_methods: list[OptionItemOut]
    invoice_statuses: list[OptionItemOut]
    payment_kinds: list[OptionItemOut]
    payment_statuses: list[OptionItemOut]
    source_types: list[OptionItemOut]
    refund_policy: dict[str, Any]
    service_items: list[BillingServiceItemOut]
    registration_fee_item: BillingServiceItemOut | None = None


class InvoiceLineInput(StrictRequestModel):
    service_item_id: int | None = None
    source_type: InvoiceSourceType = InvoiceSourceType.MANUAL
    source_id: int | None = None
    description: str | None = None
    qty: int = 1
    unit_price_paise: int | None = None
    unit_price_rupees: Decimal | int | str | None = None
    tax_basis_points: int | None = None

    @field_validator("service_item_id", "source_id")
    @classmethod
    def _v_opt_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("qty", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=100_000, field_label="Quantity")

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Description")

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bps(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points")

    @model_validator(mode="after")
    def _v_line_source_or_manual(self) -> "InvoiceLineInput":
        if self.service_item_id is None:
            if not self.description:
                raise ValueError("Description is required when no service item is selected.")
            resolve_money_input(
                paise=self.unit_price_paise,
                rupees=self.unit_price_rupees,
                field_label="Unit price",
                allow_zero=True,
                required=True,
            )
        elif self.unit_price_paise is not None or self.unit_price_rupees is not None:
            resolve_money_input(
                paise=self.unit_price_paise,
                rupees=self.unit_price_rupees,
                field_label="Unit price",
                allow_zero=True,
                required=False,
            )
        return self


class InvoiceCreateRequest(StrictRequestModel):
    patient_id: int
    episode_id: int | None = None
    issue_now: bool = False
    lines: list[InvoiceLineInput] = Field(default_factory=list, max_length=50)

    @field_validator("patient_id")
    @classmethod
    def _v_patient(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Patient ID")

    @field_validator("episode_id")
    @classmethod
    def _v_ep(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Episode ID")

    @model_validator(mode="after")
    def _v_issue_needs_lines(self) -> "InvoiceCreateRequest":
        if self.issue_now and not self.lines:
            raise ValueError("At least one line is required to issue an invoice immediately.")
        return self


class InvoiceAddLineRequest(InvoiceLineInput):
    pass


class InvoiceVoidRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=500, required=True)
        assert val is not None
        return val


class InvoiceLineOut(BaseModel):
    id: int
    invoice_id: int
    source_type: InvoiceSourceType
    source_id: int | None = None
    description: str
    qty: int
    unit_price_paise: int
    unit_price_rupees: str
    tax_basis_points: int
    tax_paise: int
    tax_rupees: str
    line_total_paise: int
    line_total_rupees: str


class InvoiceAllocationOut(BaseModel):
    id: int
    payment_id: int
    payment_code: str
    method_value: str
    business_date: date
    payment_status: PaymentStatus
    amount_paise: int
    amount_rupees: str


class InvoiceCreditOut(BaseModel):
    id: int
    payment_id: int
    payment_code: str
    by_staff_name: str
    at: datetime
    amount_paise: int
    amount_rupees: str


class InvoiceListItemOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int | None = None
    patient_code: str | None = None
    patient_name: str | None = None
    walk_in_name: str | None = None
    episode_id: int | None = None
    episode_code: str | None = None
    kind: InvoiceKind
    status: InvoiceStatus
    issued_at: datetime | None = None
    created_at: datetime
    line_count: int
    total_paise: int
    total_rupees: str
    paid_paise: int
    paid_rupees: str
    balance_paise: int
    balance_rupees: str


class InvoicePageOut(BaseModel):
    items: list[InvoiceListItemOut]
    total: int
    page: int
    page_size: int


class InvoiceDetailOut(InvoiceListItemOut):
    void_reason: str | None = None
    tax_total_paise: int
    tax_total_rupees: str
    subtotal_paise: int
    subtotal_rupees: str
    lines: list[InvoiceLineOut]
    allocations: list[InvoiceAllocationOut]
    credit_applications: list[InvoiceCreditOut]


class PaymentAllocationInput(StrictRequestModel):
    invoice_id: int
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None

    @field_validator("invoice_id")
    @classmethod
    def _v_inv(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Invoice ID")

    @model_validator(mode="after")
    def _v_amt(self) -> "PaymentAllocationInput":
        resolve_money_input(
            paise=self.amount_paise,
            rupees=self.amount_rupees,
            field_label="Allocation amount",
            allow_zero=False,
            required=True,
        )
        return self


class PaymentCreateRequest(StrictRequestModel):
    patient_id: int
    kind: PaymentKind = PaymentKind.PAYMENT
    method_value: str
    reference: str | None = None
    business_date: date | None = None
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None
    allocations: list[PaymentAllocationInput] = Field(default_factory=list, max_length=50)
    auto_allocate: bool = True

    @field_validator("patient_id")
    @classmethod
    def _v_patient(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Patient ID")

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Payment method")
        assert val is not None
        return val

    @field_validator("reference")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Reference")

    @field_validator("business_date", mode="before")
    @classmethod
    def _v_bdate(cls, v: Any) -> date | None:
        return validate_due_date(v, required=False)

    @model_validator(mode="after")
    def _v_payment(self) -> "PaymentCreateRequest":
        amt = resolve_money_input(
            paise=self.amount_paise,
            rupees=self.amount_rupees,
            field_label="Payment amount",
            allow_zero=False,
            required=True,
        )
        assert amt is not None
        if self.kind == PaymentKind.ADVANCE_DEPOSIT and self.allocations:
            raise ValueError("Advance deposits cannot have direct invoice allocations.")
        return self


class PaymentAllocateRequest(StrictRequestModel):
    allocations: list[PaymentAllocationInput] = Field(..., min_length=1, max_length=50)


class PaymentReverseRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=500, required=True)
        assert val is not None
        return val


class PaymentAllocationItemOut(BaseModel):
    id: int
    invoice_id: int | None = None
    invoice_code: str | None = None
    amount_paise: int
    amount_rupees: str


class PaymentOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int
    patient_code: str
    patient_name: str
    business_date: date
    received_at: datetime
    amount_paise: int
    amount_rupees: str
    unallocated_paise: int
    unallocated_rupees: str
    method_value: str
    reference: str | None = None
    kind: PaymentKind
    status: PaymentStatus
    reversed_reason: str | None = None
    received_by_staff_id: int
    received_by_staff_name: str
    allocations: list[PaymentAllocationItemOut] = Field(default_factory=list)


class PaymentPageOut(BaseModel):
    items: list[PaymentOut]
    total: int
    page: int
    page_size: int


class AdvanceApplyRequest(StrictRequestModel):
    patient_id: int
    invoice_id: int
    payment_id: int | None = None
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None

    @field_validator("patient_id", "invoice_id")
    @classmethod
    def _v_req_id(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("payment_id")
    @classmethod
    def _v_pay_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Payment ID")

    @model_validator(mode="after")
    def _v_amt(self) -> "AdvanceApplyRequest":
        resolve_money_input(
            paise=self.amount_paise,
            rupees=self.amount_rupees,
            field_label="Amount",
            allow_zero=False,
            required=True,
        )
        return self


class AdvanceApplyOut(BaseModel):
    credit_applications: list[InvoiceCreditOut]
    applied_paise: int
    applied_rupees: str
    invoice_balance_paise: int
    invoice_balance_rupees: str
    advance_held_paise: int
    advance_held_rupees: str


class RefundCreateRequest(StrictRequestModel):
    patient_id: int
    payment_id: int | None = None
    invoice_id: int | None = None
    method_value: str
    reason: str
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None

    @field_validator("patient_id")
    @classmethod
    def _v_patient(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Patient ID")

    @field_validator("payment_id", "invoice_id")
    @classmethod
    def _v_opt_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("method_value")
    @classmethod
    def _v_method(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Refund method")
        assert val is not None
        return val

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=500, required=True)
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_refund(self) -> "RefundCreateRequest":
        if self.payment_id is None and self.invoice_id is None:
            raise ValueError("Select a payment/advance deposit or an invoice to refund against.")
        resolve_money_input(
            paise=self.amount_paise,
            rupees=self.amount_rupees,
            field_label="Refund amount",
            allow_zero=False,
            required=True,
        )
        return self


class RefundOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int
    patient_code: str
    patient_name: str
    payment_id: int | None = None
    payment_code: str | None = None
    invoice_id: int | None = None
    invoice_code: str | None = None
    amount_paise: int
    amount_rupees: str
    reason: str
    policy_snapshot_json: dict[str, Any]
    approved_by_staff_id: int
    approved_by_staff_name: str
    refunded_at: datetime
    method_value: str


class RefundPageOut(BaseModel):
    items: list[RefundOut]
    total: int
    page: int
    page_size: int


class DuesWaiverCreateRequest(StrictRequestModel):
    episode_id: int
    reason: str
    amount_paise: int | None = None
    amount_rupees: Decimal | int | str | None = None

    @field_validator("episode_id")
    @classmethod
    def _v_ep(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Episode ID")

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=500, required=True)
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_amt(self) -> "DuesWaiverCreateRequest":
        resolve_money_input(
            paise=self.amount_paise,
            rupees=self.amount_rupees,
            field_label="Waiver amount",
            allow_zero=False,
            required=True,
        )
        return self


class DuesWaiverOut(BaseModel):
    id: int
    episode_id: int
    episode_code: str
    patient_id: int
    patient_code: str
    patient_name: str
    amount_paise: int
    amount_rupees: str
    reason: str
    approved_by_staff_id: int
    approved_by_staff_name: str
    at: datetime


class DuesWaiverPageOut(BaseModel):
    items: list[DuesWaiverOut]
    total: int
    page: int
    page_size: int


class PatientDuesRowOut(BaseModel):
    patient_id: int
    patient_code: str
    full_name: str
    masked_phone: str
    dues_paise: int
    dues_rupees: str
    advance_held_paise: int
    advance_held_rupees: str
    waived_paise: int
    waived_rupees: str
    net_dues_paise: int
    net_dues_rupees: str
    open_invoice_count: int


class PatientDuesPageOut(BaseModel):
    items: list[PatientDuesRowOut]
    total: int
    page: int
    page_size: int


class PatientEpisodeBriefOut(BaseModel):
    id: int
    code: str
    title: str
    status: str


class PatientBillingSummaryOut(BaseModel):
    patient_id: int
    patient_code: str
    full_name: str
    masked_phone: str
    dues_paise: int
    dues_rupees: str
    advance_held_paise: int
    advance_held_rupees: str
    waived_paise: int
    waived_rupees: str
    net_dues_paise: int
    net_dues_rupees: str
    registration_fee_billed: bool
    invoices: list[InvoiceListItemOut]
    payments: list[PaymentOut]
    refunds: list[RefundOut]
    waivers: list[DuesWaiverOut]
    episodes: list[PatientEpisodeBriefOut]


class DayCloseCreateRequest(StrictRequestModel):
    business_date: date | None = None
    counted_cash_paise: int | None = None
    counted_cash_rupees: Decimal | int | str | None = None
    variance_reason: str | None = None

    @field_validator("business_date", mode="before")
    @classmethod
    def _v_bdate(cls, v: Any) -> date | None:
        return validate_due_date(v, required=False)

    @field_validator("variance_reason")
    @classmethod
    def _v_reason(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_reason(v, min_length=3, max_length=500, required=False)

    @model_validator(mode="after")
    def _v_counted(self) -> "DayCloseCreateRequest":
        resolve_money_input(
            paise=self.counted_cash_paise,
            rupees=self.counted_cash_rupees,
            field_label="Counted cash",
            allow_zero=True,
            required=True,
        )
        return self


class DayCloseReopenRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class DayCloseModeSummaryOut(BaseModel):
    method_value: str
    collected_paise: int
    collected_rupees: str
    refunded_paise: int
    refunded_rupees: str
    net_paise: int
    net_rupees: str
    payment_count: int
    refund_count: int


class DayCloseRecordOut(BaseModel):
    id: int
    branch_id: int
    business_date: date
    expected_cash_paise: int
    expected_cash_rupees: str
    counted_cash_paise: int
    counted_cash_rupees: str
    variance_paise: int
    variance_rupees: str
    variance_reason: str | None = None
    status: str
    closed_by_staff_id: int
    closed_by_staff_name: str
    closed_at: datetime
    reopened_by_staff_id: int | None = None
    reopened_by_staff_name: str | None = None
    reopened_at: datetime | None = None
    reopen_reason: str | None = None


class DayClosePreviewOut(BaseModel):
    business_date: date
    status: Literal["open", "closed", "reopened"]
    expected_cash_paise: int
    expected_cash_rupees: str
    total_collected_paise: int
    total_collected_rupees: str
    total_refunded_paise: int
    total_refunded_rupees: str
    mode_totals: list[DayCloseModeSummaryOut]
    record: DayCloseRecordOut | None = None
    history: list[DayCloseRecordOut]


class ReceiptLineOut(BaseModel):
    description: str
    qty: int
    unit_price_rupees: str
    tax_basis_points: int
    tax_rupees: str
    line_total_rupees: str


class ReceiptAllocationOut(BaseModel):
    invoice_code: str
    amount_rupees: str


class ReceiptOut(BaseModel):
    receipt_kind: Literal["payment", "advance_deposit", "invoice", "refund"]
    code: str
    title: str
    status: str
    issued_at: datetime
    business_date: date | None = None
    branch_name: str
    branch_address: str | None = None
    branch_phone: str | None = None
    branch_email: str | None = None
    print_prefix: str
    letterhead_lines: list[str]
    receipt_footer: str
    logo_document_id: int | None = None
    patient_code: str | None = None
    patient_name: str
    patient_phone: str | None = None
    method_value: str | None = None
    reference: str | None = None
    amount_paise: int
    amount_rupees: str
    paid_paise: int | None = None
    paid_rupees: str | None = None
    balance_paise: int | None = None
    balance_rupees: str | None = None
    staff_name: str
    reason: str | None = None
    lines: list[ReceiptLineOut] = Field(default_factory=list)
    allocations: list[ReceiptAllocationOut] = Field(default_factory=list)
