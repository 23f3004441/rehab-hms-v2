"""Pydantic schemas for Lab orders, sample collection, results, and external referrals."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_clinical_decimal,
    validate_reason,
    validate_whole_int,
)
from app.models.enums import ExternalReferralStatus, LabFlag, LabRequestStatus
from app.schemas.patients import OptionItemOut


class LabOptionsOut(BaseModel):
    request_statuses: list[OptionItemOut]
    lab_flags: list[OptionItemOut]
    external_statuses: list[OptionItemOut]


class LabRequestTestInput(StrictRequestModel):
    test_id: int
    is_external: bool = False

    @field_validator("test_id")
    @classmethod
    def _v_test(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Test ID")


class LabRequestCreateRequest(StrictRequestModel):
    patient_id: int
    episode_id: int | None = None
    tests: list[LabRequestTestInput] = Field(..., min_length=1, max_length=30)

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


class LabResultEntryInput(StrictRequestModel):
    lab_request_test_id: int
    parameter_id: int
    value_numeric: Decimal | None = None
    value_text: str | None = None
    flag_snapshot: LabFlag | None = None

    @field_validator("lab_request_test_id", "parameter_id")
    @classmethod
    def _v_ids(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="ID")

    @field_validator("value_numeric", mode="before")
    @classmethod
    def _v_num(cls, v: Any) -> Decimal | None:
        if v is None or v == "":
            return None
        return validate_clinical_decimal(v, minimum=Decimal("-1000000"), maximum=Decimal("1000000"), field_label="Numeric result")

    @field_validator("value_text")
    @classmethod
    def _v_txt(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=500, allow_newlines=False, required=False, field_label="Result text")

    @model_validator(mode="after")
    def _v_value_present(self) -> "LabResultEntryInput":
        if self.value_numeric is None and self.value_text is None:
            raise ValueError("Provide either a numeric result or a text result.")
        return self


class LabResultsSubmitRequest(StrictRequestModel):
    results: list[LabResultEntryInput] = Field(..., min_length=1, max_length=100)


class LabRequestCancelRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=10, max_length=500, required=True)
        assert val is not None
        return val


class ExternalReferralCreateRequest(StrictRequestModel):
    lab_request_test_id: int
    external_lab_name: str

    @field_validator("lab_request_test_id")
    @classmethod
    def _v_lrt(cls, v: int) -> int:
        return validate_whole_int(v, minimum=1, field_label="Lab request test ID")

    @field_validator("external_lab_name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        val = clean_text(v, min_length=2, max_length=200, allow_newlines=False, required=True, field_label="External lab name")
        assert val is not None
        return val


class ExternalReferralReceiveRequest(StrictRequestModel):
    report_document_id: int | None = None

    @field_validator("report_document_id")
    @classmethod
    def _v_doc(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Document ID")


class LabResultOut(BaseModel):
    id: int | None = None
    lab_request_test_id: int
    parameter_id: int
    parameter_name: str
    unit: str | None = None
    ref_low: str | None = None
    ref_high: str | None = None
    ref_text: str | None = None
    value_numeric: str | None = None
    value_text: str | None = None
    flag_snapshot: LabFlag | None = None
    entered_by_staff_name: str | None = None
    verified_by_staff_name: str | None = None
    released_at: datetime | None = None


class ExternalReferralOut(BaseModel):
    id: int
    lab_request_test_id: int
    request_id: int
    request_code: str
    patient_code: str
    patient_name: str
    test_name: str
    external_lab_name: str
    sent_at: datetime
    status: ExternalReferralStatus
    report_document_id: int | None = None


class LabRequestTestOut(BaseModel):
    id: int
    request_id: int
    test_id: int
    test_code: str
    test_name: str
    group_name: str | None = None
    price_paise: int
    price_rupees: str
    is_external: bool
    results: list[LabResultOut] = Field(default_factory=list)
    external_referrals: list[ExternalReferralOut] = Field(default_factory=list)


class LabRequestOut(BaseModel):
    id: int
    code: str
    branch_id: int
    patient_id: int
    patient_code: str
    patient_name: str
    episode_id: int | None = None
    ordered_by_staff_id: int
    ordered_by_name: str
    status: LabRequestStatus
    collected_at: datetime | None = None
    collected_by_staff_name: str | None = None
    cancel_reason: str | None = None
    created_at: datetime
    tests: list[LabRequestTestOut] = Field(default_factory=list)


class LabRequestPageOut(BaseModel):
    items: list[LabRequestOut]
    total: int
    page: int
    page_size: int
