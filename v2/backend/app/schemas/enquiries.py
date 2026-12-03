"""Pydantic schemas for Enquiries and Follow-ups."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import EnquiryStatus


class EnquiryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=1, max_length=40)
    source_value: str | None = Field(default=None, max_length=100)
    need: str | None = Field(default=None, max_length=1000)


class EnquiryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, min_length=1, max_length=40)
    source_value: str | None = Field(default=None, max_length=100)
    need: str | None = Field(default=None, max_length=1000)


class EnquiryFollowupCreateRequest(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class EnquiryLostRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class EnquiryConvertRequest(BaseModel):
    patient_id: int = Field(ge=1)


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
    followups: list[EnquiryFollowupOut] = Field(default_factory=list)


class EnquiryPageOut(BaseModel):
    items: list[EnquiryListItemOut]
    total: int
    page: int
    page_size: int
