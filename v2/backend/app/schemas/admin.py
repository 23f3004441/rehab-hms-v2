"""Admin schemas for staff, roles/permissions, and all 10 catalogues."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.validation import (
    StrictRequestModel,
    clean_text,
    validate_clinical_decimal,
    validate_email,
    validate_joined_on,
    validate_money_paise,
    validate_money_rupees,
    validate_person_name,
    validate_phone_org,
    validate_phone_person,
    validate_reason,
    validate_registration_no,
    validate_short_code,
    validate_username,
    validate_whole_int,
)
from app.models.enums import (
    WEEKDAY_KEYS,
    EmploymentType,
    EquipmentStatus,
    InventoryKind,
    OutcomeDirection,
    PermissionLevel,
    RefListKey,
    SampleType,
    ServiceKind,
    ServicePricing,
    VitalKey,
)


def rupees_to_paise(raw: Decimal | int | str) -> int:
    """Convert a rupees value with up to 2 decimal places into exact non-negative integer paise."""
    return validate_money_rupees(raw, allow_zero=True, field_label="Amount")


def paise_to_rupees_str(paise: int) -> str:
    """Format integer paise as exact decimal rupees string with 2 decimals."""
    whole, frac = divmod(paise, 100)
    return f"{whole}.{frac:02d}"


def resolve_paise(
    *,
    paise: int | None,
    rupees: Decimal | int | str | None,
    field_label: str = "amount",
    required: bool = True,
) -> int | None:
    """Resolve either *_paise or *_rupees into exact integer paise."""
    if paise is not None and rupees is not None:
        converted = validate_money_rupees(rupees, allow_zero=True, field_label=field_label)
        p_val = validate_money_paise(paise, allow_zero=True, field_label=field_label)
        if converted != p_val:
            raise ValueError(f"Conflicting {field_label} values between paise and rupees.")
        return p_val
    if paise is not None:
        return validate_money_paise(paise, allow_zero=True, field_label=field_label)
    if rupees is not None:
        return validate_money_rupees(rupees, allow_zero=True, field_label=field_label)
    if required:
        raise ValueError(f"{field_label} is required.")
    return None


def _opt_short_text(v: str | None, label: str = "Value", max_len: int = 200) -> str | None:
    return clean_text(v, min_length=1, max_length=max_len, allow_newlines=False, required=False, field_label=label)


def _req_short_text(v: str, label: str = "Name", max_len: int = 200) -> str:
    val = clean_text(v, min_length=1, max_length=max_len, allow_newlines=False, required=True, field_label=label)
    assert val is not None
    return val


def _opt_long_text(v: str | None, label: str = "Text") -> str | None:
    return clean_text(v, min_length=1, max_length=2000, allow_newlines=True, required=False, field_label=label)


def _pos_id_list(values: list[Any], label: str = "ID") -> list[int]:
    return [validate_whole_int(x, minimum=1, field_label=label) for x in values]


# ---- Staff ----


class _StaffHrIn(StrictRequestModel):
    """DB-2B HR fields on staff (department, employment type, weekly off days)."""

    department_id: int | None = None
    employment_type: EmploymentType | None = None
    weekly_off: list[str] | None = Field(default=None, max_length=7)

    @field_validator("department_id", mode="before")
    @classmethod
    def _v_dept(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=2_000_000_000, field_label="Department") if v is not None else None

    @field_validator("weekly_off")
    @classmethod
    def _v_off(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [str(x) for x in v]
        bad = [x for x in cleaned if x not in WEEKDAY_KEYS]
        if bad:
            raise ValueError("Weekly off days must be from Monday to Sunday.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Each weekly off day can be chosen only once.")
        return [d for d in WEEKDAY_KEYS if d in cleaned]


class StaffCreateRequest(_StaffHrIn):
    full_name: str
    username: str
    phone: str | None = None
    email: str | None = None
    designation: str | None = None
    registration_no: str | None = None
    joined_on: date | None = None
    role_ids: list[int] = Field(default_factory=list, max_length=20)
    branch_ids: list[int] = Field(default_factory=list, max_length=20)

    @field_validator("full_name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("username")
    @classmethod
    def _v_user(cls, v: str) -> str:
        return validate_username(v)

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return validate_phone_person(v)

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return validate_email(v, required=False)

    @field_validator("designation")
    @classmethod
    def _v_desig(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Designation", 100)

    @field_validator("registration_no")
    @classmethod
    def _v_reg(cls, v: str | None) -> str | None:
        return validate_registration_no(v, required=False)

    @field_validator("joined_on")
    @classmethod
    def _v_joined(cls, v: date | None) -> date | None:
        return validate_joined_on(v, required=False)

    @field_validator("role_ids", "branch_ids", mode="before")
    @classmethod
    def _v_ids(cls, v: list[Any]) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("Must be a list of IDs.")
        return _pos_id_list(v)


class StaffUpdateRequest(_StaffHrIn):
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    designation: str | None = None
    registration_no: str | None = None
    joined_on: date | None = None
    role_ids: list[int] | None = None
    branch_ids: list[int] | None = None

    @field_validator("full_name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return validate_person_name(v) if v is not None else None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str | None) -> str | None:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return validate_phone_person(v)

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return validate_email(v, required=False)

    @field_validator("designation")
    @classmethod
    def _v_desig(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Designation", 100)

    @field_validator("registration_no")
    @classmethod
    def _v_reg(cls, v: str | None) -> str | None:
        return validate_registration_no(v, required=False)

    @field_validator("joined_on")
    @classmethod
    def _v_joined(cls, v: date | None) -> date | None:
        return validate_joined_on(v, required=False)

    @field_validator("role_ids", "branch_ids", mode="before")
    @classmethod
    def _v_ids(cls, v: list[Any] | None) -> list[int] | None:
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("Must be a list of IDs.")
        return _pos_id_list(v)


class StaffRolesUpdateRequest(StrictRequestModel):
    role_ids: list[int]

    @field_validator("role_ids", mode="before")
    @classmethod
    def _v_ids(cls, v: list[Any]) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("Must be a list of role IDs.")
        return _pos_id_list(v, "Role ID")


class StaffBranchesUpdateRequest(StrictRequestModel):
    branch_ids: list[int] = Field(min_length=1)

    @field_validator("branch_ids", mode="before")
    @classmethod
    def _v_ids(cls, v: list[Any]) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("Must be a list of branch IDs.")
        return _pos_id_list(v, "Branch ID")


class StaffStatusChangeRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        val = validate_reason(v, min_length=3, max_length=2000, required=True)
        assert val is not None
        return val


class RoleBadgeOut(BaseModel):
    id: int
    name: str
    is_active: bool


class BranchRefOut(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool


class StaffOut(BaseModel):
    id: int
    code: str
    full_name: str
    username: str | None
    phone: str | None
    email: str | None
    designation: str | None
    registration_no: str | None
    joined_on: date | None
    department_id: int | None = None
    department_name: str | None = None
    employment_type: str | None = None
    weekly_off: list[str] = Field(default_factory=list)
    status: str
    must_change_password: bool | None
    deactivated_at: datetime | None
    deactivated_reason: str | None
    roles: list[RoleBadgeOut]
    branches: list[BranchRefOut]


class StaffCreateResponse(BaseModel):
    staff: StaffOut
    temporary_password: str


class ResetPasswordResponse(BaseModel):
    staff_id: int
    temporary_password: str


# ---- Roles & Permissions ----


class PermissionItemOut(BaseModel):
    id: int
    key: str
    area: str
    label: str
    kind: str
    max_level: str


class RoleCreateRequest(StrictRequestModel):
    name: str
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Role name", 100)

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str | None) -> str | None:
        return _opt_long_text(v, "Description")


class RoleUpdateRequest(StrictRequestModel):
    name: str | None = None
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Role name", 100) if v is not None else None

    @field_validator("description")
    @classmethod
    def _v_desc(cls, v: str | None) -> str | None:
        return _opt_long_text(v, "Description")


class RolePermissionEntry(StrictRequestModel):
    permission_key: str
    level: PermissionLevel | Literal["none"]

    @field_validator("permission_key")
    @classmethod
    def _v_key(cls, v: str) -> str:
        return _req_short_text(v, "Permission key", 100)


class RolePermissionsPutRequest(StrictRequestModel):
    grants: list[RolePermissionEntry]


class RoleOut(BaseModel):
    id: int
    name: str
    description: str | None
    is_system: bool
    is_active: bool
    assigned_staff_count: int
    permissions: dict[str, str]


class RoleGridResponse(BaseModel):
    role: RoleOut
    catalogue: list[PermissionItemOut]


# ---- Catalogues ----


class ServiceItemCreateRequest(StrictRequestModel):
    name: str
    kind: ServiceKind
    pricing: ServicePricing
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    ward_type_value: str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = 0

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Service name", 200)

    @field_validator("ward_type_value")
    @classmethod
    def _v_ward(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Ward type", 100)

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points")

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class ServiceItemUpdateRequest(StrictRequestModel):
    name: str | None = None
    kind: ServiceKind | None = None
    pricing: ServicePricing | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    ward_type_value: str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Service name", 200) if v is not None else None

    @field_validator("ward_type_value")
    @classmethod
    def _v_ward(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Ward type", 100)

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points") if v is not None else None

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class ServiceItemOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    kind: str
    pricing: str
    price_paise: int
    price_rupees: str
    ward_type_value: str | None
    tax_enabled: bool
    tax_basis_points: int
    is_active: bool


class PackageCreateRequest(StrictRequestModel):
    name: str
    sessions_count: int
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    valid_days: int
    tax_enabled: bool = False
    tax_basis_points: int = 0

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Package name", 200)

    @field_validator("sessions_count", mode="before")
    @classmethod
    def _v_sess(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=200, field_label="Sessions count")

    @field_validator("valid_days", mode="before")
    @classmethod
    def _v_days(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=1, maximum=3650, field_label="Valid days")

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points")

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class PackageUpdateRequest(StrictRequestModel):
    name: str | None = None
    sessions_count: int | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    valid_days: int | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Package name", 200) if v is not None else None

    @field_validator("sessions_count", mode="before")
    @classmethod
    def _v_sess(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=200, field_label="Sessions count") if v is not None else None

    @field_validator("valid_days", mode="before")
    @classmethod
    def _v_days(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=3650, field_label="Valid days") if v is not None else None

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points") if v is not None else None

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class PackageOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    sessions_count: int
    price_paise: int
    price_rupees: str
    valid_days: int
    tax_enabled: bool
    tax_basis_points: int
    is_active: bool



# ---- DB-2B optional-field mixins (shared by create and update requests) ----


class _ExerciseDefaultsIn(StrictRequestModel):
    default_sets: int | None = None
    default_reps: int | None = None

    @field_validator("default_sets", mode="before")
    @classmethod
    def _v_sets(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=50, field_label="Default sets") if v is not None else None

    @field_validator("default_reps", mode="before")
    @classmethod
    def _v_reps(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=500, field_label="Default reps") if v is not None else None


class _EquipmentFieldsIn(StrictRequestModel):
    serial_number: str | None = None
    last_service_date: date | None = None
    next_service_due: date | None = None
    equipment_status: EquipmentStatus | None = None

    @field_validator("serial_number")
    @classmethod
    def _v_serial(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Serial number", 100)

    @field_validator("last_service_date", "next_service_due")
    @classmethod
    def _v_service_dates(cls, v: date | None) -> date | None:
        if v is not None and not (date(2000, 1, 1) <= v <= date(2100, 12, 31)):
            raise ValueError("Service date must be between the years 2000 and 2100.")
        return v


class _LabDetailsIn(StrictRequestModel):
    sample_type: SampleType | None = None
    fasting_required: bool | None = None
    turnaround_hours: int | None = None

    @field_validator("turnaround_hours", mode="before")
    @classmethod
    def _v_tat(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, maximum=2160, field_label="Turnaround hours") if v is not None else None


class _MeasureDepthIn(StrictRequestModel):
    version: str | None = None
    uses_region: bool | None = None
    uses_side: bool | None = None
    uses_movement: bool | None = None
    keywords: str | None = None

    @field_validator("version")
    @classmethod
    def _v_version(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Measure version", 20)

    @field_validator("keywords")
    @classmethod
    def _v_keywords(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Keywords", 300)


class ExerciseCreateRequest(_ExerciseDefaultsIn):
    name: str
    body_region: str | None = None
    instructions: str | None = None
    media_document_id: int | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Exercise name", 200)

    @field_validator("body_region")
    @classmethod
    def _v_region(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Body region", 100)

    @field_validator("instructions")
    @classmethod
    def _v_inst(cls, v: str | None) -> str | None:
        return _opt_long_text(v, "Instructions")

    @field_validator("media_document_id", mode="before")
    @classmethod
    def _v_doc(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, field_label="Media document ID") if v is not None else None


class ExerciseUpdateRequest(_ExerciseDefaultsIn):
    name: str | None = None
    body_region: str | None = None
    instructions: str | None = None
    media_document_id: int | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Exercise name", 200) if v is not None else None

    @field_validator("body_region")
    @classmethod
    def _v_region(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Body region", 100)

    @field_validator("instructions")
    @classmethod
    def _v_inst(cls, v: str | None) -> str | None:
        return _opt_long_text(v, "Instructions")

    @field_validator("media_document_id", mode="before")
    @classmethod
    def _v_doc(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, field_label="Media document ID") if v is not None else None


class ExerciseOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    body_region: str | None
    instructions: str | None
    media_document_id: int | None
    default_sets: int | None = None
    default_reps: int | None = None
    is_active: bool


class InventoryItemCreateRequest(_EquipmentFieldsIn):
    name: str
    kind: InventoryKind
    unit: str
    reorder_level: int = 0
    mrp_paise: int | None = None
    mrp_rupees: Decimal | int | str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = 0
    requires_prescription: bool = False

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Item name", 200)

    @field_validator("unit")
    @classmethod
    def _v_unit(cls, v: str) -> str:
        return _req_short_text(v, "Unit", 50)

    @field_validator("reorder_level", mode="before")
    @classmethod
    def _v_reorder(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=1_000_000, field_label="Reorder level")

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points")

    @field_validator("mrp_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="MRP") if v is not None else None

    @field_validator("mrp_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="MRP")
        return v


class InventoryItemUpdateRequest(_EquipmentFieldsIn):
    name: str | None = None
    kind: InventoryKind | None = None
    unit: str | None = None
    reorder_level: int | None = None
    mrp_paise: int | None = None
    mrp_rupees: Decimal | int | str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = None
    requires_prescription: bool | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Item name", 200) if v is not None else None

    @field_validator("unit")
    @classmethod
    def _v_unit(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Unit", 50) if v is not None else None

    @field_validator("reorder_level", mode="before")
    @classmethod
    def _v_reorder(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=1_000_000, field_label="Reorder level") if v is not None else None

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points") if v is not None else None

    @field_validator("mrp_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="MRP") if v is not None else None

    @field_validator("mrp_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="MRP")
        return v


class InventoryItemOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    kind: str
    unit: str
    reorder_level: int
    mrp_paise: int
    mrp_rupees: str
    tax_enabled: bool
    tax_basis_points: int
    requires_prescription: bool
    serial_number: str | None = None
    last_service_date: date | None = None
    next_service_due: date | None = None
    equipment_status: str | None = None
    is_active: bool


class SupplierCreateRequest(StrictRequestModel):
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Supplier name", 200)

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


class SupplierUpdateRequest(StrictRequestModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Supplier name", 200) if v is not None else None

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


class SupplierOut(BaseModel):
    id: int
    branch_id: int
    name: str
    phone: str | None
    email: str | None
    address: str | None
    is_active: bool


class LabParameterIn(StrictRequestModel):
    id: int | None = None
    name: str
    unit: str | None = None
    ref_low: Decimal | None = None
    ref_high: Decimal | None = None
    ref_text: str | None = None
    sort_order: int = 0

    @field_validator("id", mode="before")
    @classmethod
    def _v_id(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=1, field_label="Parameter ID") if v is not None else None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Parameter name", 200)

    @field_validator("unit")
    @classmethod
    def _v_unit(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Unit", 50)

    @field_validator("ref_low", "ref_high", mode="before")
    @classmethod
    def _v_ref_num(cls, v: Any) -> Decimal | None:
        return validate_clinical_decimal(v, field_label="Reference value") if v is not None else None

    @field_validator("ref_text")
    @classmethod
    def _v_ref_text(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Reference text", 200)

    @field_validator("sort_order", mode="before")
    @classmethod
    def _v_order(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Sort order")


class LabParameterOut(BaseModel):
    id: int
    test_id: int
    name: str
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    ref_text: str | None
    sort_order: int


class LabTestCreateRequest(_LabDetailsIn):
    name: str
    group_name: str | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = 0
    parameters: list[LabParameterIn] = Field(default_factory=list, max_length=50)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Test name", 200)

    @field_validator("group_name")
    @classmethod
    def _v_group(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Group name", 100)

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points")

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class LabTestUpdateRequest(_LabDetailsIn):
    name: str | None = None
    group_name: str | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = None
    is_active: bool | None = None
    parameters: list[LabParameterIn] | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Test name", 200) if v is not None else None

    @field_validator("group_name")
    @classmethod
    def _v_group(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Group name", 100)

    @field_validator("tax_basis_points", mode="before")
    @classmethod
    def _v_bp(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points") if v is not None else None

    @field_validator("price_paise", mode="before")
    @classmethod
    def _v_paise(cls, v: Any) -> int | None:
        return validate_money_paise(v, allow_zero=True, field_label="Price") if v is not None else None

    @field_validator("price_rupees")
    @classmethod
    def _v_rupees(cls, v: Any) -> Any:
        if v is not None:
            validate_money_rupees(v, allow_zero=True, field_label="Price")
        return v


class LabTestOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    group_name: str | None
    price_paise: int
    price_rupees: str
    tax_enabled: bool
    tax_basis_points: int
    sample_type: str | None = None
    fasting_required: bool = False
    turnaround_hours: int | None = None
    is_active: bool
    parameters: list[LabParameterOut]


class DiagnosisCreateRequest(StrictRequestModel):
    name: str
    body_region: str | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Diagnosis name", 200)

    @field_validator("body_region")
    @classmethod
    def _v_region(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Body region", 100)


class DiagnosisUpdateRequest(StrictRequestModel):
    name: str | None = None
    body_region: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Diagnosis name", 200) if v is not None else None

    @field_validator("body_region")
    @classmethod
    def _v_region(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Body region", 100)


class DiagnosisOut(BaseModel):
    id: int
    name: str
    body_region: str | None
    is_active: bool


class OutcomeMeasureCreateRequest(_MeasureDepthIn):
    code: str
    name: str
    scale_min: Decimal | None = None
    scale_max: Decimal | None = None
    direction: OutcomeDirection
    unit: str | None = None
    diagnosis_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("code")
    @classmethod
    def _v_code(cls, v: str) -> str:
        return validate_short_code(v, field_label="Measure code")

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        return _req_short_text(v, "Measure name", 200)

    @field_validator("scale_min", "scale_max", mode="before")
    @classmethod
    def _v_scale(cls, v: Any) -> Decimal | None:
        return validate_clinical_decimal(v, field_label="Scale bound") if v is not None else None

    @field_validator("unit")
    @classmethod
    def _v_unit(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Unit", 50)

    @field_validator("diagnosis_ids", mode="before")
    @classmethod
    def _v_diag_ids(cls, v: list[Any]) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("Must be a list of diagnosis IDs.")
        return _pos_id_list(v, "Diagnosis ID")


class OutcomeMeasureUpdateRequest(_MeasureDepthIn):
    code: str | None = None
    name: str | None = None
    scale_min: Decimal | None = None
    scale_max: Decimal | None = None
    direction: OutcomeDirection | None = None
    unit: str | None = None
    is_active: bool | None = None
    diagnosis_ids: list[int] | None = None

    @field_validator("code")
    @classmethod
    def _v_code(cls, v: str | None) -> str | None:
        return validate_short_code(v, field_label="Measure code") if v is not None else None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Measure name", 200) if v is not None else None

    @field_validator("scale_min", "scale_max", mode="before")
    @classmethod
    def _v_scale(cls, v: Any) -> Decimal | None:
        return validate_clinical_decimal(v, field_label="Scale bound") if v is not None else None

    @field_validator("unit")
    @classmethod
    def _v_unit(cls, v: str | None) -> str | None:
        return _opt_short_text(v, "Unit", 50)

    @field_validator("diagnosis_ids", mode="before")
    @classmethod
    def _v_diag_ids(cls, v: list[Any] | None) -> list[int] | None:
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("Must be a list of diagnosis IDs.")
        return _pos_id_list(v, "Diagnosis ID")


class OutcomeMeasureOut(BaseModel):
    id: int
    code: str
    name: str
    scale_min: str | None
    scale_max: str | None
    direction: str
    unit: str | None
    version: str = "1"
    uses_region: bool = False
    uses_side: bool = False
    uses_movement: bool = False
    keywords: str | None = None
    is_active: bool
    diagnosis_ids: list[int]


class VitalRangeCreateRequest(StrictRequestModel):
    vital_key: VitalKey
    low: Decimal
    high: Decimal
    age_min_years: int = 0
    age_max_years: int = 150

    @field_validator("low", "high", mode="before")
    @classmethod
    def _v_threshold(cls, v: Any) -> Decimal:
        return validate_clinical_decimal(v, minimum=Decimal("0"), maximum=Decimal("1000"), field_label="Threshold")

    @field_validator("age_min_years", "age_max_years", mode="before")
    @classmethod
    def _v_age(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=150, field_label="Age bound")


class VitalRangeUpdateRequest(StrictRequestModel):
    vital_key: VitalKey | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    age_min_years: int | None = None
    age_max_years: int | None = None

    @field_validator("low", "high", mode="before")
    @classmethod
    def _v_threshold(cls, v: Any) -> Decimal | None:
        return (
            validate_clinical_decimal(v, minimum=Decimal("0"), maximum=Decimal("1000"), field_label="Threshold")
            if v is not None
            else None
        )

    @field_validator("age_min_years", "age_max_years", mode="before")
    @classmethod
    def _v_age(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=150, field_label="Age bound") if v is not None else None


class VitalRangeOut(BaseModel):
    id: int
    vital_key: str
    low: str
    high: str
    age_min_years: int
    age_max_years: int


class RefItemCreateRequest(StrictRequestModel):
    list_key: RefListKey
    value: str
    label: str
    sort_order: int = 0

    @field_validator("value")
    @classmethod
    def _v_val(cls, v: str) -> str:
        return _req_short_text(v, "Stored value", 120)

    @field_validator("label")
    @classmethod
    def _v_lbl(cls, v: str) -> str:
        return _req_short_text(v, "Display label", 200)

    @field_validator("sort_order", mode="before")
    @classmethod
    def _v_order(cls, v: Any) -> int:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Sort order")


class RefItemUpdateRequest(StrictRequestModel):
    label: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None

    @field_validator("label")
    @classmethod
    def _v_lbl(cls, v: str | None) -> str | None:
        return _req_short_text(v, "Display label", 200) if v is not None else None

    @field_validator("sort_order", mode="before")
    @classmethod
    def _v_order(cls, v: Any) -> int | None:
        return validate_whole_int(v, minimum=0, maximum=10_000, field_label="Sort order") if v is not None else None


class RefItemOut(BaseModel):
    id: int
    list_key: str
    value: str
    label: str
    sort_order: int
    is_active: bool
