"""Pydantic schemas for Enquiries and Follow-ups."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, field_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_person_name,
    validate_phone_person,
    validate_reason,
    validate_whole_int,
)
from app.models.enums import EnquiryStatus


class EnquiryCreateRequest(StrictRequestModel):
    name: str
    phone: str
    source_value: str | None = None
    need: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str) -> str:
        return validate_phone_person(v)

    @field_validator("source_value")
    @classmethod
    def _v_source(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Source")

    @field_validator("need")
    @classmethod
    def _v_need(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=False, field_label="Clinical need")


class EnquiryUpdateRequest(StrictRequestModel):
    name: str | None = None
    phone: str | None = None
    source_value: str | None = None
    need: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return validate_person_name(v) if v is not None else None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return validate_phone_person(v) if v is not None else None

    @field_validator("source_value")
    @classmethod
    def _v_source(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Source")

    @field_validator("need")
    @classmethod
    def _v_need(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=False, field_label="Clinical need")


class EnquiryFollowupCreateRequest(StrictRequestModel):
    note: str

    @field_validator("note")
    @classmethod
    def _v_note(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=True, field_label="Follow-up note")
        assert val is not None
        return val


class EnquiryLostRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=2000, required=True)
        assert val is not None
        return val


class EnquiryConvertRequest(StrictRequestModel):
    patient_id: int

    @field_validator("patient_id", mode="before")
    @classmethod
    def _v_pid(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Patient ID")


class EnquiryFollowupOut(BaseModel):
    id: int
    enquiry_id: int
    at: datetime
    note: str
    by_staff_id: int | None
    by_staff_name: str | None


class EnquiryListItemOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    phone: str
    source_value: str | None
    need: str | None
    status: EnquiryStatus
    lost_reason: str | None
    converted_patient_id: int | None
    converted_patient_code: str | None
    enquired_at: datetime
    last_followup_at: datetime | None
    last_followup_note: str | None
    followup_count: int


class EnquiryDetailOut(EnquiryListItemOut):
    followups: list[EnquiryFollowupOut] = []


class EnquiryPageOut(BaseModel):
    items: list[EnquiryListItemOut]
    total: int
    page: int
    page_size: int
