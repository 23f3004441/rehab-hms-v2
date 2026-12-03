"""Admin schemas for staff, roles/permissions, and all 10 catalogues."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    InventoryKind,
    OutcomeDirection,
    PermissionLevel,
    RefListKey,
    ServiceKind,
    ServicePricing,
    VitalKey,
)


def rupees_to_paise(raw: Decimal | int | str) -> int:
    """Convert a rupees value with up to 2 decimal places into exact non-negative integer paise."""
    if isinstance(raw, bool):
        raise ValueError("Money value cannot be a boolean")
    try:
        dec = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid money amount: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError("Money amount must be finite")
    if dec < 0:
        raise ValueError("Money amount must be >= 0")
    normalized = dec.normalize()
    if isinstance(normalized.as_tuple().exponent, int) and normalized.as_tuple().exponent < -2:
        raise ValueError("Money amount may have at most 2 decimal places")
    return int((dec * 100).to_integral_exact())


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
        converted = rupees_to_paise(rupees)
        if converted != paise:
            raise ValueError(f"Conflicting {field_label} values between paise and rupees")
        return paise
    if paise is not None:
        if paise < 0:
            raise ValueError(f"{field_label}_paise must be >= 0")
        return paise
    if rupees is not None:
        return rupees_to_paise(rupees)
    if required:
        raise ValueError(f"{field_label}_paise or {field_label}_rupees is required")
    return None


# ---- Staff ----


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    username: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    designation: str | None = Field(default=None, max_length=120)
    registration_no: str | None = Field(default=None, max_length=120)
    joined_on: date | None = None
    role_ids: list[int] = Field(default_factory=list)
    branch_ids: list[int] = Field(default_factory=list)


class StaffUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    designation: str | None = Field(default=None, max_length=120)
    registration_no: str | None = Field(default=None, max_length=120)
    joined_on: date | None = None
    role_ids: list[int] | None = None
    branch_ids: list[int] | None = None


class StaffRolesUpdateRequest(BaseModel):
    role_ids: list[int]


class StaffBranchesUpdateRequest(BaseModel):
    branch_ids: list[int] = Field(min_length=1)


class StaffStatusChangeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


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


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class RoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class RolePermissionEntry(BaseModel):
    permission_key: str
    level: PermissionLevel | Literal["none"]


class RolePermissionsPutRequest(BaseModel):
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


class ServiceItemCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: ServiceKind
    pricing: ServicePricing
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    ward_type_value: str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = Field(default=0, ge=0, le=10000)


class ServiceItemUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: ServiceKind | None = None
    pricing: ServicePricing | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    ward_type_value: str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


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


class PackageCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sessions_count: int = Field(ge=1)
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    valid_days: int = Field(ge=1)
    tax_enabled: bool = False
    tax_basis_points: int = Field(default=0, ge=0, le=10000)


class PackageUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    sessions_count: int | None = Field(default=None, ge=1)
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    valid_days: int | None = Field(default=None, ge=1)
    tax_enabled: bool | None = None
    tax_basis_points: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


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


class ExerciseCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    body_region: str | None = None
    instructions: str | None = None
    media_document_id: int | None = None


class ExerciseUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    body_region: str | None = None
    instructions: str | None = None
    media_document_id: int | None = None
    is_active: bool | None = None


class ExerciseOut(BaseModel):
    id: int
    code: str
    branch_id: int
    name: str
    body_region: str | None
    instructions: str | None
    media_document_id: int | None
    is_active: bool


class InventoryItemCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: InventoryKind
    unit: str = Field(min_length=1, max_length=50)
    reorder_level: int = Field(default=0, ge=0)
    mrp_paise: int | None = None
    mrp_rupees: Decimal | int | str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = Field(default=0, ge=0, le=10000)
    requires_prescription: bool = False


class InventoryItemUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: InventoryKind | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=50)
    reorder_level: int | None = Field(default=None, ge=0)
    mrp_paise: int | None = None
    mrp_rupees: Decimal | int | str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = Field(default=None, ge=0, le=10000)
    requires_prescription: bool | None = None
    is_active: bool | None = None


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
    is_active: bool


class SupplierCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = None
    email: str | None = None
    address: str | None = None


class SupplierUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    is_active: bool | None = None


class SupplierOut(BaseModel):
    id: int
    branch_id: int
    name: str
    phone: str | None
    email: str | None
    address: str | None
    is_active: bool


class LabParameterIn(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=200)
    unit: str | None = None
    ref_low: Decimal | None = None
    ref_high: Decimal | None = None
    ref_text: str | None = None
    sort_order: int = 0


class LabParameterOut(BaseModel):
    id: int
    test_id: int
    name: str
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    ref_text: str | None
    sort_order: int


class LabTestCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    group_name: str | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    tax_enabled: bool = False
    tax_basis_points: int = Field(default=0, ge=0, le=10000)
    parameters: list[LabParameterIn] = Field(default_factory=list)


class LabTestUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    group_name: str | None = None
    price_paise: int | None = None
    price_rupees: Decimal | int | str | None = None
    tax_enabled: bool | None = None
    tax_basis_points: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None
    parameters: list[LabParameterIn] | None = None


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
    is_active: bool
    parameters: list[LabParameterOut]


class DiagnosisCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    body_region: str | None = None


class DiagnosisUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    body_region: str | None = None
    is_active: bool | None = None


class DiagnosisOut(BaseModel):
    id: int
    name: str
    body_region: str | None
    is_active: bool


class OutcomeMeasureCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=200)
    scale_min: Decimal | None = None
    scale_max: Decimal | None = None
    direction: OutcomeDirection
    unit: str | None = None
    diagnosis_ids: list[int] = Field(default_factory=list)


class OutcomeMeasureUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=60)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    scale_min: Decimal | None = None
    scale_max: Decimal | None = None
    direction: OutcomeDirection | None = None
    unit: str | None = None
    is_active: bool | None = None
    diagnosis_ids: list[int] | None = None


class OutcomeMeasureOut(BaseModel):
    id: int
    code: str
    name: str
    scale_min: str | None
    scale_max: str | None
    direction: str
    unit: str | None
    is_active: bool
    diagnosis_ids: list[int]


class VitalRangeCreateRequest(BaseModel):
    vital_key: VitalKey
    low: Decimal
    high: Decimal
    age_min_years: int = Field(default=0, ge=0)
    age_max_years: int = Field(default=150, ge=0)


class VitalRangeUpdateRequest(BaseModel):
    vital_key: VitalKey | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    age_min_years: int | None = Field(default=None, ge=0)
    age_max_years: int | None = Field(default=None, ge=0)


class VitalRangeOut(BaseModel):
    id: int
    vital_key: str
    low: str
    high: str
    age_min_years: int
    age_max_years: int


class RefItemCreateRequest(BaseModel):
    list_key: RefListKey
    value: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=200)
    sort_order: int = 0


class RefItemUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=200)
    sort_order: int | None = None
    is_active: bool | None = None


class RefItemOut(BaseModel):
    id: int
    list_key: str
    value: str
    label: str
    sort_order: int
    is_active: bool
