"""DB-2B schemas: diagnostic centres, therapy templates, equipment due-soon, staff pay components."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core.validation import (
    StrictRequestModel,
    validate_email,
    validate_money_rupees,
    validate_person_name,
    validate_phone_org,
    validate_whole_int,
)
from app.models.enums import PayComponentKind
from app.schemas.admin import _opt_long_text, _opt_short_text, _req_short_text


# ---- Diagnostic centres ----


class _CentreFieldsIn(StrictRequestModel):
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None

    @field_validator("contact_person")
    @classmethod
    def _v_contact(cls, v: str | None) -> str | None:
        return validate_person_name(v) if v is not None and v.strip() else None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return validate_phone_org(v, required=False)

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return validate_email(v, required=False)

    @field_validator("address")
    @classmethod
    def _v_addr(cls, v: str | None) -> str | None:
        return _opt_long_text(v, "Address")


class DiagnosticCentreCreateRequest(_CentreFieldsIn):
    name: str

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Centre name", 200)


class DiagnosticCentreUpdateRequest(_CentreFieldsIn):
    name: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Centre name", 200) if v is not None else None


class DiagnosticCentreOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    is_active: bool


# ---- Therapy templates ----


class TemplateExerciseIn(StrictRequestModel):
    exercise_id: int
    sets: int | None = None
    reps: int | None = None

    @field_validator("exercise_id", mode="before")
    @classmethod
    def _v_ex(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=2_000_000_000, field_label="Exercise")

    @field_validator("sets", mode="before")
    @classmethod
    def _v_sets(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=50, field_label="Sets") if v is not None else None

    @field_validator("reps", mode="before")
    @classmethod
    def _v_reps(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=500, field_label="Reps") if v is not None else None


class TemplateExerciseOut(BaseModel):
    exercise_id: int
    exercise_name: str
    sets: int | None
    reps: int | None
    sort_order: int


class _TemplateFieldsIn(StrictRequestModel):
    body_region: str | None = None
    modalities: str | None = None

    @field_validator("body_region")
    @classmethod
    def _v_region(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Body region", 100)

    @field_validator("modalities")
    @classmethod
    def _v_mod(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Modalities", 300)


class TherapyTemplateCreateRequest(_TemplateFieldsIn):
    name: str
    note_text: str
    exercises: list[TemplateExerciseIn] = Field(default_factory=list, max_length=40)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Template name", 200)

    @field_validator("note_text")
    @classmethod
    def _v_note(cls, v: str) -> str:
        out = _opt_long_text(v, "Note text")
        if not out:
            raise ValueError("Note text is required.")
        return out


class TherapyTemplateUpdateRequest(_TemplateFieldsIn):
    name: str | None = None
    note_text: str | None = None
    is_active: bool | None = None
    exercises: list[TemplateExerciseIn] | None = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Template name", 200) if v is not None else None

    @field_validator("note_text")
    @classmethod
    def _v_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        out = _opt_long_text(v, "Note text")
        if not out:
            raise ValueError("Note text is required.")
        return out


class TherapyTemplateOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    body_region: str | None
    note_text: str
    modalities: str | None
    is_active: bool
    exercises: list[TemplateExerciseOut]


# ---- Equipment due soon ----


class EquipmentDueOut(BaseModel):
    id: int
    code: str
    name: str
    serial_number: str | None
    equipment_status: str | None
    last_service_date: date | None
    next_service_due: date | None
    days_until_due: int | None
    state: str  # overdue, due_soon, not_scheduled, ok


class EquipmentDueListOut(BaseModel):
    today: date
    window_days: int
    items: list[EquipmentDueOut]


# ---- Staff pay components ----


class PayComponentIn(StrictRequestModel):
    kind: PayComponentKind
    name: str
    amount_rupees: Decimal | int | str

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Component name", 100)

    @field_validator("amount_rupees")
    @classmethod
    def _v_amt(cls, v: Any) -> Any:
        validate_money_rupees(v, allow_zero=False, field_label="Amount")
        return v

    def paise(self) -> int:
        return validate_money_rupees(self.amount_rupees, allow_zero=False, field_label="Amount")


class PayComponentsReplaceRequest(StrictRequestModel):
    components: list[PayComponentIn] = Field(default_factory=list, max_length=30)


class PayComponentOut(BaseModel):
    id: int
    kind: str
    name: str
    amount_paise: int
    amount_rupees: str
    is_active: bool


class PayComponentsOut(BaseModel):
    staff_id: int
    components: list[PayComponentOut]
    total_allowance_paise: int
    total_deduction_paise: int
