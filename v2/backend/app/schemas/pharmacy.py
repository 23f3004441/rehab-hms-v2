"""Pydantic schemas for Pharmacy, Stock, Batches, Suppliers, Purchase Orders, and Prescriptions."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_due_date,
    validate_reason,
    validate_short_code,
    validate_whole_int,
)
from app.models.enums import (
    InventoryKind,
    PrescriptionStatus,
    PurchaseOrderStatus,
    StockMovementReason,
)
from app.schemas.admin import InventoryItemOut, SupplierOut, resolve_paise
from app.schemas.patients import OptionItemOut


class PharmacyOptionsOut(BaseModel):
    inventory_kinds: list[OptionItemOut]
    prescription_statuses: list[OptionItemOut]
    po_statuses: list[OptionItemOut]
    movement_reasons: list[OptionItemOut]


class StockBatchOut(BaseModel):
    id: int
    item_id: int
    batch_no: str
    expiry_date: date | None = None
    cost_paise: int
    cost_rupees: str
    qty_on_hand: int


class StockItemSummaryOut(BaseModel):
    item: InventoryItemOut
    qty_on_hand: int
    low_stock: bool
    batches: list[StockBatchOut]


class StockMovementOut(BaseModel):
    id: int
    item_id: int
    item_code: str
    item_name: str
    batch_id: int
    batch_no: str
    qty_delta: int
    reason: StockMovementReason
    ref_type: str | None = None
    ref_id: int | None = None
    at: datetime
    by_staff_name: str


class StockAdjustRequest(StrictRequestModel):
    item_id: int
    batch_no: str
    expiry_date: date | None = None
    cost_paise: int | None = None
    cost_rupees: Decimal | int | str | None = None
    qty_delta: int
    movement_reason: StockMovementReason = StockMovementReason.ADJUSTMENT
    reason: str

    @field_validator("item_id")
    @classmethod
    def _v_item(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Item ID")

    @field_validator("batch_no")
    @classmethod
    def _v_batch(cls, v: str) -> str:
        return validate_short_code(v, field_label="Batch number")

    @field_validator("expiry_date", mode="before")
    @classmethod
    def _v_exp(cls, v: Any) -> date | None:
        return validate_due_date(v, required=False)

    @field_validator("qty_delta")
    @classmethod
    def _v_delta(cls, v: int) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or v == 0:
            raise ValueError("Quantity delta must be a non-zero integer.")
        if abs(v) > 1_000_000:
            raise ValueError("Quantity delta is out of range.")
        return v

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val

    @model_validator(mode="after")
    def _v_cost(self) -> "StockAdjustRequest":
        if self.movement_reason not in (
            StockMovementReason.RECEIPT,
            StockMovementReason.ADJUSTMENT,
            StockMovementReason.RETURN,
            StockMovementReason.USAGE,
        ):
            raise ValueError("Use purchase order receipt or dispensing for that movement reason.")
        if self.cost_paise is not None or self.cost_rupees is not None:
            resolve_paise(paise=self.cost_paise, rupees=self.cost_rupees, field_label="Unit cost", required=False)
        return self


class POLineInput(StrictRequestModel):
    item_id: int
    qty_ordered: int
    cost_paise: int | None = None
    cost_rupees: Decimal | int | str | None = None

    @field_validator("item_id")
    @classmethod
    def _v_item(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Item ID")

    @field_validator("qty_ordered", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=1_000_000, field_label="Ordered quantity")

    @model_validator(mode="after")
    def _v_cost(self) -> "POLineInput":
        resolve_paise(paise=self.cost_paise, rupees=self.cost_rupees, field_label="Unit cost", required=True)
        return self


class POCreateRequest(StrictRequestModel):
    supplier_id: int
    lines: list[POLineInput] = Field(..., min_length=1, max_length=50)

    @field_validator("supplier_id")
    @classmethod
    def _v_sup(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Supplier ID")


class POReceiveLineInput(StrictRequestModel):
    po_line_id: int
    qty: int
    batch_no: str
    expiry_date: date | None = None

    @field_validator("po_line_id")
    @classmethod
    def _v_line(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="PO line ID")

    @field_validator("qty", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=1_000_000, field_label="Received quantity")

    @field_validator("batch_no")
    @classmethod
    def _v_batch(cls, v: str) -> str:
        return validate_short_code(v, field_label="Batch number")

    @field_validator("expiry_date", mode="before")
    @classmethod
    def _v_exp(cls, v: Any) -> date | None:
        return validate_due_date(v, required=False)


class POReceiveRequest(StrictRequestModel):
    items: list[POReceiveLineInput] = Field(..., min_length=1, max_length=50)


class POCancelRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class POLineOut(BaseModel):
    id: int
    item_id: int
    item_code: str
    item_name: str
    unit: str
    qty_ordered: int
    qty_received: int
    qty_remaining: int
    cost_paise: int
    cost_rupees: str


class PurchaseOrderOut(BaseModel):
    id: int
    code: str
    branch_id: int
    supplier_id: int
    supplier_name: str
    status: PurchaseOrderStatus
    ordered_at: datetime | None = None
    created_at: datetime
    total_paise: int
    total_rupees: str
    lines: list[POLineOut]


class PrescriptionItemInput(StrictRequestModel):
    item_id: int
    qty: int
    dose: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None

    @field_validator("item_id")
    @classmethod
    def _v_item(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Item ID")

    @field_validator("qty", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=10_000, field_label="Quantity")

    @field_validator("dose", "frequency", "duration")
    @classmethod
    def _v_short(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Dosage field")

    @field_validator("instructions")
    @classmethod
    def _v_inst(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=500, allow_newlines=True, required=False, field_label="Instructions")


class PrescriptionCreateRequest(StrictRequestModel):
    patient_id: int
    episode_id: int | None = None
    notes: str | None = None
    items: list[PrescriptionItemInput] = Field(..., min_length=1, max_length=30)

    @field_validator("patient_id")
    @classmethod
    def _v_pt(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Patient ID")

    @field_validator("episode_id")
    @classmethod
    def _v_ep(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Episode ID")

    @field_validator("notes")
    @classmethod
    def _v_notes(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=1000, allow_newlines=True, required=False, field_label="Notes")


class DispenseLineInput(StrictRequestModel):
    prescription_item_id: int
    batch_id: int
    qty: int

    @field_validator("prescription_item_id", "batch_id")
    @classmethod
    def _v_ids(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("qty", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=10_000, field_label="Dispense quantity")


class PrescriptionDispenseRequest(StrictRequestModel):
    lines: list[DispenseLineInput] = Field(..., min_length=1, max_length=30)
    allergy_override_reason: str | None = None

    @field_validator("allergy_override_reason")
    @classmethod
    def _v_override(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_reason(v, min_length=10, max_length=500, required=False)


class PrescriptionCancelRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class DispenseRecordOut(BaseModel):
    id: int
    prescription_item_id: int
    qty: int
    batch_id: int
    batch_no: str
    dispensed_by_staff_name: str
    at: datetime
    allergy_override_reason: str | None = None


class PrescriptionItemOut(BaseModel):
    id: int
    item_id: int
    item_code: str
    item_name: str
    unit: str
    mrp_paise: int
    mrp_rupees: str
    dose: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None
    qty: int
    qty_dispensed: int
    qty_remaining: int
    available_batches: list[StockBatchOut] = Field(default_factory=list)
    dispenses: list[DispenseRecordOut] = Field(default_factory=list)


class PatientAllergyAlertOut(BaseModel):
    substance: str
    reaction: str | None = None
    severity: str


class PrescriptionOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int
    patient_code: str
    patient_name: str
    episode_id: int | None = None
    prescriber_staff_id: int
    prescriber_name: str
    status: PrescriptionStatus
    notes: str | None = None
    created_at: datetime
    has_severe_allergy: bool
    allergies: list[PatientAllergyAlertOut] = Field(default_factory=list)
    items: list[PrescriptionItemOut] = Field(default_factory=list)


class PrescriptionPageOut(BaseModel):
    items: list[PrescriptionOut]
    total: int
    page: int
    page_size: int
