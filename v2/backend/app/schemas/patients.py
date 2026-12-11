"""Pydantic schemas for Patients, Guardians, Allergies, Duplicate Check, and Options."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_dob,
    validate_email,
    validate_person_name,
    validate_phone_person,
    validate_pincode,
    validate_reason,
    validate_whole_int,
)
from app.models.enums import AllergySeverity, BloodGroup, MaritalStatus, PatientPriority, PatientStatus, Sex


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


class GuardianInput(StrictRequestModel):
    name: str
    phone: str
    relationship_value: str
    is_primary: bool = True

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str) -> str:
        return validate_phone_person(v)

    @field_validator("relationship_value")
    @classmethod
    def _v_rel(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Relationship")
        assert val is not None
        return val


class GuardianCreateRequest(GuardianInput):
    is_primary: bool = False


class GuardianUpdateRequest(StrictRequestModel):
    name: str | None = None
    phone: str | None = None
    relationship_value: str | None = None
    is_primary: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return validate_person_name(v) if v is not None else None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return validate_phone_person(v) if v is not None else None

    @field_validator("relationship_value")
    @classmethod
    def _v_rel(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Relationship")


class GuardianDeactivateRequest(StrictRequestModel):
    reason: str | None = None

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str | None) -> str | None:
        return validate_reason(v, min_length=3, max_length=2000, required=False)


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


class AllergyInput(StrictRequestModel):
    substance: str
    reaction: str | None = None
    severity: AllergySeverity

    @field_validator("substance")
    @classmethod
    def _v_sub(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Substance")
        assert val is not None
        return val

    @field_validator("reaction")
    @classmethod
    def _v_react(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=False, field_label="Reaction")


class AllergyUpdateRequest(StrictRequestModel):
    substance: str | None = None
    reaction: str | None = None
    severity: AllergySeverity | None = None
    is_active: bool | None = None

    @field_validator("substance")
    @classmethod
    def _v_sub(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Substance")

    @field_validator("reaction")
    @classmethod
    def _v_react(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=False, field_label="Reaction")


class AllergyOut(BaseModel):
    id: int
    patient_id: int
    substance: str
    reaction: str | None
    severity: str
    recorded_by_staff_id: int | None
    is_active: bool


class PatientExtrasIn(StrictRequestModel):
    """DB-2B patient fields shared by create and update (all optional)."""

    email: str | None = None
    blood_group: BloodGroup | None = None
    marital_status: MaritalStatus | None = None
    priority: PatientPriority | None = None
    referring_doctor: str | None = None
    referral_centre: str | None = None
    known_conditions: str | None = None

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return validate_email(v, required=False)

    @field_validator("referring_doctor")
    @classmethod
    def _v_ref_doc(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=False, field_label="Referring doctor")

    @field_validator("referral_centre")
    @classmethod
    def _v_ref_centre(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=False, field_label="Referral centre")

    @field_validator("known_conditions")
    @classmethod
    def _v_known(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=1000, allow_newlines=True, required=False, field_label="Known conditions")


class PatientCreateRequest(PatientExtrasIn):
    full_name: str
    date_of_birth: date | None = None
    dob_is_approximate: bool = False
    age_years: int | None = None
    sex: Sex
    phone: str
    address_line: str
    city: str
    state: str | None = None
    pincode: str | None = None
    id_type_value: str | None = None
    id_number: str | None = None
    no_id_basis: str | None = None
    referral_source_value: str | None = None
    referred_by: str | None = None
    guardians: list[GuardianInput] = Field(default_factory=list, max_length=10)
    allergies: list[AllergyInput] = Field(default_factory=list, max_length=30)
    confirm_not_duplicate: bool = False
    enquiry_id: int | None = None

    @field_validator("full_name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("date_of_birth")
    @classmethod
    def _v_dob(cls, v: date | None) -> date | None:
        return validate_dob(v) if v is not None else None

    @field_validator("age_years", mode="before")
    @classmethod
    def _v_age(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=0, maximum=120, field_label="Age")

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str) -> str:
        return validate_phone_person(v)

    @field_validator("address_line")
    @classmethod
    def _v_addr(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=True, field_label="Address line")
        assert val is not None
        return val

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        val = clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="City")
        assert val is not None
        return val

    @field_validator("state")
    @classmethod
    def _v_state(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="State")

    @field_validator("pincode")
    @classmethod
    def _v_pin(cls, v: str | None) -> str | None:
        return validate_pincode(v, required=False)

    @field_validator("id_type_value")
    @classmethod
    def _v_id_type(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="ID type")

    @field_validator("id_number")
    @classmethod
    def _v_id_num(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=20, allow_newlines=False, required=False, field_label="ID number")

    @field_validator("no_id_basis")
    @classmethod
    def _v_basis(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="No ID basis")

    @field_validator("referral_source_value")
    @classmethod
    def _v_ref_src(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Referral source")

    @field_validator("referred_by")
    @classmethod
    def _v_ref_by(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=False, field_label="Referred by")

    @field_validator("enquiry_id", mode="before")
    @classmethod
    def _v_enq_id(cls, v: int | None) -> int | None:
        if v is None:
            return None
        return validate_whole_int(v, minimum=1, field_label="Enquiry ID")


class PatientDuplicateCheckGuardian(StrictRequestModel):
    name: str | None = None
    phone: str | None = None
    relationship_value: str | None = None
    is_primary: bool = True

    @field_validator("name", "relationship_value")
    @classmethod
    def _v_opt(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Guardian field")

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=25, allow_newlines=False, required=False, field_label="Guardian phone")


class PatientDuplicateCheckRequest(StrictRequestModel):
    full_name: str | None = None
    date_of_birth: date | None = None
    age_years: int | None = None
    phone: str | None = None
    id_type_value: str | None = None
    id_number: str | None = None
    guardians: list[PatientDuplicateCheckGuardian] = Field(default_factory=list, max_length=10)

    @field_validator("full_name", "id_type_value")
    @classmethod
    def _v_clean(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Field")

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=25, allow_newlines=False, required=False, field_label="Phone")

    @field_validator("id_number")
    @classmethod
    def _v_id_num(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=20, allow_newlines=False, required=False, field_label="ID number")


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


class PatientUpdateRequest(PatientExtrasIn):
    full_name: str | None = None
    date_of_birth: date | None = None
    dob_is_approximate: bool | None = None
    sex: Sex | None = None
    phone: str | None = None
    address_line: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    id_type_value: str | None = None
    id_number: str | None = None
    referral_source_value: str | None = None
    referred_by: str | None = None
    reason: str | None = None

    @field_validator("full_name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return validate_person_name(v) if v is not None else None

    @field_validator("date_of_birth")
    @classmethod
    def _v_dob(cls, v: date | None) -> date | None:
        return validate_dob(v) if v is not None else None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        return validate_phone_person(v) if v is not None else None

    @field_validator("address_line")
    @classmethod
    def _v_addr(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=True, field_label="Address line")

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="City")

    @field_validator("state")
    @classmethod
    def _v_state(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="State")

    @field_validator("pincode")
    @classmethod
    def _v_pin(cls, v: str | None) -> str | None:
        return validate_pincode(v, required=False)

    @field_validator("id_type_value", "referral_source_value")
    @classmethod
    def _v_opt_id(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Identity or source")

    @field_validator("id_number")
    @classmethod
    def _v_id_num(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=20, allow_newlines=False, required=False, field_label="ID number")

    @field_validator("referred_by")
    @classmethod
    def _v_ref_by(cls, v: str | None) -> str | None:
        return clean_text(v, min_length=1, max_length=200, allow_newlines=False, required=False, field_label="Referred by")

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str | None) -> str | None:
        return validate_reason(v, min_length=3, max_length=2000, required=False)


class PatientStatusChangeRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=2000, required=True)
        assert val is not None
        return val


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
    email: str | None
    blood_group: str | None
    marital_status: str | None
    priority: str
    referring_doctor: str | None
    referral_centre: str | None
    known_conditions: str | None
    status: PatientStatus
    deactivated_reason: str | None
    registered_at: datetime
    registered_by_staff_id: int | None
    has_severe_allergy: bool
    guardians: list[GuardianOut]
    allergies: list[AllergyOut]
