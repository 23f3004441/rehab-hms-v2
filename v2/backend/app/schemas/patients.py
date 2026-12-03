"""Pydantic schemas for Patients, Guardians, Allergies, Duplicate Check, and Options."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import AllergySeverity, PatientStatus, Sex


class OptionItemOut(BaseModel):
    value: str
    label: str


class PatientOptionsOut(BaseModel):
    id_types: list[OptionItemOut]
    referral_sources: list[OptionItemOut]
    guardian_relationships: list[OptionItemOut]
    sexes: list[OptionItemOut]
    allergy_severities: list[OptionItemOut]
    enquiry_statuses: list[OptionItemOut]
    patient_statuses: list[OptionItemOut]


class GuardianInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=1, max_length=40)
    relationship_value: str = Field(min_length=1, max_length=100)
    is_primary: bool = True


class GuardianCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=1, max_length=40)
    relationship_value: str = Field(min_length=1, max_length=100)
    is_primary: bool = False


class GuardianUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, min_length=1, max_length=40)
    relationship_value: str | None = Field(default=None, min_length=1, max_length=100)
    is_primary: bool | None = None


class GuardianDeactivateRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class GuardianOut(BaseModel):
    id: int
    patient_id: int
    name: str
    phone: str
    relationship_value: str
    is_primary: bool
    is_active: bool = True
    deactivated_at: datetime | None = None
    deactivated_by_staff_id: int | None = None


class AllergyInput(BaseModel):
    substance: str = Field(min_length=1, max_length=200)
    reaction: str | None = Field(default=None, max_length=500)
    severity: AllergySeverity


class AllergyUpdateRequest(BaseModel):
    substance: str | None = Field(default=None, min_length=1, max_length=200)
    reaction: str | None = Field(default=None, max_length=500)
    severity: AllergySeverity | None = None
    is_active: bool | None = None


class AllergyOut(BaseModel):
    id: int
    patient_id: int
    substance: str
    reaction: str | None
    severity: str
    recorded_by_staff_id: int | None
    is_active: bool


class PatientCreateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date | None = None
    dob_is_approximate: bool = False
    age_years: int | None = Field(default=None, ge=0, le=130)
    sex: Sex
    phone: str = Field(min_length=1, max_length=40)
    address_line: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    pincode: str | None = Field(default=None, max_length=20)
    id_type_value: str | None = Field(default=None, max_length=100)
    id_number: str | None = Field(default=None, max_length=100)
    no_id_basis: str | None = Field(default=None, max_length=100)
    referral_source_value: str | None = Field(default=None, max_length=100)
    referred_by: str | None = Field(default=None, max_length=200)
    guardians: list[GuardianInput] = Field(default_factory=list)
    allergies: list[AllergyInput] = Field(default_factory=list)
    confirm_not_duplicate: bool = False
    enquiry_id: int | None = None


class PatientDuplicateCheckRequest(BaseModel):
    full_name: str | None = None
    date_of_birth: date | None = None
    age_years: int | None = None
    phone: str | None = None
    id_type_value: str | None = None
    id_number: str | None = None
    guardians: list[GuardianInput] = Field(default_factory=list)


class PatientDuplicateCandidateOut(BaseModel):
    id: int
    code: str
    full_name: str
    age: int
    dob_is_approximate: bool = False
    sex: str
    masked_phone: str
    status: str


class PatientDuplicateCheckResponse(BaseModel):
    already_registered: PatientDuplicateCandidateOut | None = None
    possible_duplicates: list[PatientDuplicateCandidateOut] = Field(default_factory=list)


class PatientUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    date_of_birth: date | None = None
    dob_is_approximate: bool | None = None
    sex: Sex | None = None
    phone: str | None = Field(default=None, min_length=1, max_length=40)
    address_line: str | None = Field(default=None, min_length=1, max_length=500)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    pincode: str | None = Field(default=None, max_length=20)
    id_type_value: str | None = Field(default=None, max_length=100)
    id_number: str | None = Field(default=None, max_length=100)
    referral_source_value: str | None = Field(default=None, max_length=100)
    referred_by: str | None = Field(default=None, max_length=200)
    reason: str | None = Field(default=None, max_length=500)


class PatientStatusChangeRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class PatientListItemOut(BaseModel):
    id: int
    code: str
    full_name: str
    age: int
    dob_is_approximate: bool = False
    sex: str
    masked_phone: str
    masked_id: str | None
    id_type_value: str | None
    city: str | None
    status: str
    registered_at: datetime
    not_yet_booked: bool
    has_severe_allergy: bool


class PatientPageOut(BaseModel):
    items: list[PatientListItemOut]
    total: int
    page: int
    page_size: int
    not_yet_booked_count: int


class PatientDetailOut(BaseModel):
    id: int
    code: str
    full_name: str
    date_of_birth: date
    dob_is_approximate: bool = False
    age: int
    sex: str
    phone: str
    address_line: str | None
    city: str | None
    state: str | None
    pincode: str | None
    home_branch_id: int
    home_branch_name: str | None
    id_type_value: str | None
    id_number: str | None
    id_number_norm: str | None
    no_id_basis: str | None
    referral_source_value: str | None
    referred_by: str | None
    status: PatientStatus
    deactivated_reason: str | None
    registered_at: datetime
    registered_by_staff_id: int | None
    has_severe_allergy: bool
    guardians: list[GuardianOut]
    allergies: list[AllergyOut]
