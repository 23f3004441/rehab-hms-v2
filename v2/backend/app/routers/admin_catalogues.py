"""Admin catalogue CRUD endpoints across all 10 domain catalogues (branch-scoped where applicable)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID, FieldValidationError, escape_like, validate_search_query
from app.db.codes import CODE_PREFIXES, next_code
from app.db.deps import get_db
from app.models.catalogues import (
    Diagnosis,
    DiagnosisMeasure,
    Exercise,
    InventoryItem,
    LabTest,
    LabTestParameter,
    OutcomeMeasure,
    Package,
    ServiceItem,
    Supplier,
    VitalRange,
)
from app.models.enums import (
    EquipmentStatus,
    InventoryKind,
    OutcomeDirection,
    RefListKey,
    ServiceKind,
    ServicePricing,
    VitalKey,
    enum_values,
)
from app.models.foundation import RefItem
from app.schemas.admin import (
    DiagnosisCreateRequest,
    DiagnosisOut,
    DiagnosisUpdateRequest,
    ExerciseCreateRequest,
    ExerciseOut,
    ExerciseUpdateRequest,
    InventoryItemCreateRequest,
    InventoryItemOut,
    InventoryItemUpdateRequest,
    LabParameterOut,
    LabTestCreateRequest,
    LabTestOut,
    LabTestUpdateRequest,
    OutcomeMeasureCreateRequest,
    OutcomeMeasureOut,
    OutcomeMeasureUpdateRequest,
    PackageCreateRequest,
    PackageOut,
    PackageUpdateRequest,
    RefItemCreateRequest,
    RefItemOut,
    RefItemUpdateRequest,
    ServiceItemCreateRequest,
    ServiceItemOut,
    ServiceItemUpdateRequest,
    SupplierCreateRequest,
    SupplierOut,
    SupplierUpdateRequest,
    VitalRangeCreateRequest,
    VitalRangeOut,
    VitalRangeUpdateRequest,
    paise_to_rupees_str,
    resolve_paise,
)

router = APIRouter(prefix="/api/catalogues", dependencies=[Depends(enforce_csrf)])


PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


def _filter_name_q(stmt, col, q: str | None):
    clean = validate_search_query(q)
    if clean:
        return stmt.where(col.ilike(f"%{escape_like(clean)}%", escape="\\"))
    return stmt


def _safe_resolve_paise(*, paise, rupees, label: str, required: bool) -> int | None:
    try:
        return resolve_paise(paise=paise, rupees=rupees, field_label=label, required=required)
    except ValueError as exc:
        field_key = f"{label}_rupees" if rupees is not None else f"{label}_paise"
        raise FieldValidationError({field_key: str(exc)}) from exc


@router.get("/options")
def get_catalogue_options(
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
) -> dict[str, list[dict[str, str]]]:
    """Return canonical enum dropdown options for catalogue forms."""
    def _opts(vals: tuple[str, ...]) -> list[dict[str, str]]:
        return [{"value": v, "label": v.replace("_", " ").capitalize()} for v in vals]

    return {
        "service_kinds": _opts(enum_values(ServiceKind)),
        "service_pricing": _opts(enum_values(ServicePricing)),
        "inventory_kinds": _opts(enum_values(InventoryKind)),
        "outcome_directions": _opts(enum_values(OutcomeDirection)),
        "vital_keys": _opts(enum_values(VitalKey)),
        "ref_list_keys": _opts(enum_values(RefListKey)),
    }


# ---- 1. Service Items ----


def _service_out(row: ServiceItem) -> ServiceItemOut:
    return ServiceItemOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        kind=row.kind,
        pricing=row.pricing,
        price_paise=row.price_paise,
        price_rupees=paise_to_rupees_str(row.price_paise),
        ward_type_value=row.ward_type_value,
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        is_active=row.is_active,
    )


def _service_snap(row: ServiceItem) -> dict:
    return _service_out(row).model_dump()


@router.get("/services", response_model=list[ServiceItemOut])
def list_services(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[ServiceItemOut]:
    stmt = select(ServiceItem).where(ServiceItem.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(ServiceItem.is_active.is_(True))
    stmt = _filter_name_q(stmt, ServiceItem.name, q)
    return [_service_out(r) for r in db.scalars(stmt.order_by(ServiceItem.id.asc())).all()]


@router.post("/services", response_model=ServiceItemOut, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceItemCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ServiceItemOut:
    price_paise = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=True)
    ward_type = payload.ward_type_value.strip() if payload.ward_type_value else None
    if payload.kind == ServiceKind.BED_DAY and not ward_type:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "WARD_TYPE_REQUIRED",
            "ward_type_value is required when kind is bed_day",
        )

    row = ServiceItem(
        code=next_code(db, CODE_PREFIXES["service_item"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        kind=payload.kind.value,
        pricing=payload.pricing.value,
        price_paise=price_paise,  # type: ignore[arg-type]
        ward_type_value=ward_type,
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_ACTIVE_SERVICE_PRICE",
            "An active service price already exists for this branch, kind, and ward type",
        ) from exc

    write_audit(db, ctx, action="service_item.create", entity_type="service_item", entity_id=row.id, after=_service_snap(row))
    db.commit()
    return _service_out(row)


@router.put("/services/{item_id}", response_model=ServiceItemOut)
def update_service(
    item_id: PositiveId,
    payload: ServiceItemUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ServiceItemOut:
    row = db.scalar(select(ServiceItem).where(ServiceItem.id == item_id, ServiceItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SERVICE_NOT_FOUND", "Service item not found")

    before = _service_snap(row)
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.kind is not None:
        row.kind = payload.kind.value
    if payload.pricing is not None:
        row.pricing = payload.pricing.value
    new_price = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=False)
    if new_price is not None:
        row.price_paise = new_price
    if payload.ward_type_value is not None:
        row.ward_type_value = payload.ward_type_value.strip() or None
    if payload.tax_enabled is not None:
        row.tax_enabled = payload.tax_enabled
    if payload.tax_basis_points is not None:
        row.tax_basis_points = payload.tax_basis_points
    if payload.is_active is not None:
        row.is_active = payload.is_active
    if row.kind == ServiceKind.BED_DAY.value and not row.ward_type_value:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "WARD_TYPE_REQUIRED",
            "ward_type_value is required when kind is bed_day",
        )
    row.updated_by_staff_id = ctx.staff_id

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_ACTIVE_SERVICE_PRICE",
            "An active service price already exists for this branch, kind, and ward type",
        ) from exc

    write_audit(db, ctx, action="service_item.update", entity_type="service_item", entity_id=row.id, before=before, after=_service_snap(row))
    db.commit()
    return _service_out(row)


@router.post("/services/{item_id}/deactivate", response_model=ServiceItemOut)
def deactivate_service(
    item_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ServiceItemOut:
    row = db.scalar(select(ServiceItem).where(ServiceItem.id == item_id, ServiceItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SERVICE_NOT_FOUND", "Service item not found")
    before = _service_snap(row)
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    write_audit(db, ctx, action="service_item.deactivate", entity_type="service_item", entity_id=row.id, before=before, after=_service_snap(row))
    db.commit()
    return _service_out(row)


# ---- 2. Packages ----


def _package_out(row: Package) -> PackageOut:
    return PackageOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        sessions_count=row.sessions_count,
        price_paise=row.price_paise,
        price_rupees=paise_to_rupees_str(row.price_paise),
        valid_days=row.valid_days,
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        is_active=row.is_active,
    )


@router.get("/packages", response_model=list[PackageOut])
def list_packages(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[PackageOut]:
    stmt = select(Package).where(Package.branch_id == ctx.branch_id)
    stmt = _filter_name_q(stmt, Package.name, q)
    return [_package_out(r) for r in db.scalars(stmt.order_by(Package.id.asc())).all()]


@router.post("/packages", response_model=PackageOut, status_code=status.HTTP_201_CREATED)
def create_package(
    payload: PackageCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PackageOut:
    price_paise = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=True)
    row = Package(
        code=next_code(db, CODE_PREFIXES["package"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        sessions_count=payload.sessions_count,
        price_paise=price_paise,  # type: ignore[arg-type]
        valid_days=payload.valid_days,
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _package_out(row)
    write_audit(db, ctx, action="package.create", entity_type="package", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/packages/{pkg_id}", response_model=PackageOut)
def update_package(
    pkg_id: PositiveId,
    payload: PackageUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PackageOut:
    row = db.scalar(select(Package).where(Package.id == pkg_id, Package.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PACKAGE_NOT_FOUND", "Package not found")
    before = _package_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.sessions_count is not None:
        row.sessions_count = payload.sessions_count
    new_price = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=False)
    if new_price is not None:
        row.price_paise = new_price
    if payload.valid_days is not None:
        row.valid_days = payload.valid_days
    if payload.tax_enabled is not None:
        row.tax_enabled = payload.tax_enabled
    if payload.tax_basis_points is not None:
        row.tax_basis_points = payload.tax_basis_points
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _package_out(row)
    write_audit(db, ctx, action="package.update", entity_type="package", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/packages/{pkg_id}/deactivate", response_model=PackageOut)
def deactivate_package(
    pkg_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PackageOut:
    row = db.scalar(select(Package).where(Package.id == pkg_id, Package.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PACKAGE_NOT_FOUND", "Package not found")
    before = _package_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _package_out(row)
    write_audit(db, ctx, action="package.deactivate", entity_type="package", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 3. Exercises ----


def _exercise_out(row: Exercise) -> ExerciseOut:
    return ExerciseOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        body_region=row.body_region,
        instructions=row.instructions,
        media_document_id=row.media_document_id,
        default_sets=row.default_sets,
        default_reps=row.default_reps,
        is_active=row.is_active,
    )


@router.get("/exercises", response_model=list[ExerciseOut])
def list_exercises(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[ExerciseOut]:
    stmt = select(Exercise).where(Exercise.branch_id == ctx.branch_id)
    stmt = _filter_name_q(stmt, Exercise.name, q)
    return [_exercise_out(r) for r in db.scalars(stmt.order_by(Exercise.id.asc())).all()]


@router.post("/exercises", response_model=ExerciseOut, status_code=status.HTTP_201_CREATED)
def create_exercise(
    payload: ExerciseCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ExerciseOut:
    row = Exercise(
        code=next_code(db, CODE_PREFIXES["exercise"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        body_region=payload.body_region.strip() if payload.body_region else None,
        instructions=payload.instructions.strip() if payload.instructions else None,
        media_document_id=payload.media_document_id,
        default_sets=payload.default_sets,
        default_reps=payload.default_reps,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _exercise_out(row)
    write_audit(db, ctx, action="exercise.create", entity_type="exercise", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/exercises/{exercise_id}", response_model=ExerciseOut)
def update_exercise(
    exercise_id: PositiveId,
    payload: ExerciseUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ExerciseOut:
    row = db.scalar(select(Exercise).where(Exercise.id == exercise_id, Exercise.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "EXERCISE_NOT_FOUND", "Exercise not found")
    before = _exercise_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.body_region is not None:
        row.body_region = payload.body_region.strip() or None
    if payload.instructions is not None:
        row.instructions = payload.instructions.strip() or None
    if payload.media_document_id is not None:
        row.media_document_id = payload.media_document_id
    if "default_sets" in payload.model_fields_set:
        row.default_sets = payload.default_sets
    if "default_reps" in payload.model_fields_set:
        row.default_reps = payload.default_reps
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _exercise_out(row)
    write_audit(db, ctx, action="exercise.update", entity_type="exercise", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/exercises/{exercise_id}/deactivate", response_model=ExerciseOut)
def deactivate_exercise(
    exercise_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ExerciseOut:
    row = db.scalar(select(Exercise).where(Exercise.id == exercise_id, Exercise.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "EXERCISE_NOT_FOUND", "Exercise not found")
    before = _exercise_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _exercise_out(row)
    write_audit(db, ctx, action="exercise.deactivate", entity_type="exercise", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 4. Inventory Items ----


def _check_equipment_fields(kind: str, serial, last_service, next_due, eq_status) -> None:
    """Service fields apply to equipment only; the date order is checked in plain words."""
    has_any = any(v is not None and v != "" for v in (serial, last_service, next_due, eq_status))
    if kind != InventoryKind.EQUIPMENT.value and has_any:
        raise FieldValidationError(
            {"serial_number": "Serial number and service details apply only to items of kind Equipment."}
        )
    if last_service is not None and next_due is not None and next_due < last_service:
        raise FieldValidationError({"next_service_due": "Next service due cannot be before the last service date."})


def _equipment_status_for(kind: str, eq_status) -> str | None:
    if kind != InventoryKind.EQUIPMENT.value:
        return None
    return eq_status.value if eq_status is not None else EquipmentStatus.IN_SERVICE.value


def _apply_equipment_update(row: InventoryItem, payload) -> None:
    sent = payload.model_fields_set
    new_kind = row.kind
    serial = row.serial_number
    last_service = row.last_service_date
    next_due = row.next_service_due
    eq_status = row.equipment_status
    if "serial_number" in sent:
        serial = payload.serial_number.strip() if payload.serial_number else None
    if "last_service_date" in sent:
        last_service = payload.last_service_date
    if "next_service_due" in sent:
        next_due = payload.next_service_due
    if "equipment_status" in sent:
        eq_status = payload.equipment_status.value if payload.equipment_status else None
    if new_kind != InventoryKind.EQUIPMENT.value:
        if "equipment_status" not in sent:
            eq_status = None  # moving an item away from Equipment drops its automatic status
        if any(v is not None for v in (serial, last_service, next_due, eq_status)):
            raise FieldValidationError(
                {"serial_number": "Serial number and service details apply only to items of kind Equipment."}
            )
    else:
        _check_equipment_fields(new_kind, serial, last_service, next_due, eq_status)
        eq_status = eq_status or EquipmentStatus.IN_SERVICE.value
    row.serial_number, row.last_service_date, row.next_service_due, row.equipment_status = (
        serial, last_service, next_due, eq_status,
    )


def _inv_out(row: InventoryItem) -> InventoryItemOut:
    return InventoryItemOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        kind=row.kind,
        unit=row.unit,
        reorder_level=row.reorder_level,
        mrp_paise=row.mrp_paise,
        mrp_rupees=paise_to_rupees_str(row.mrp_paise),
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        requires_prescription=row.requires_prescription,
        serial_number=row.serial_number,
        last_service_date=row.last_service_date,
        next_service_due=row.next_service_due,
        equipment_status=row.equipment_status,
        is_active=row.is_active,
    )


@router.get("/inventory-items", response_model=list[InventoryItemOut])
def list_inventory_items(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[InventoryItemOut]:
    stmt = select(InventoryItem).where(InventoryItem.branch_id == ctx.branch_id)
    stmt = _filter_name_q(stmt, InventoryItem.name, q)
    return [_inv_out(r) for r in db.scalars(stmt.order_by(InventoryItem.id.asc())).all()]


@router.post("/inventory-items", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    payload: InventoryItemCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    mrp_paise = _safe_resolve_paise(paise=payload.mrp_paise, rupees=payload.mrp_rupees, label="mrp", required=False)
    _check_equipment_fields(payload.kind.value, payload.serial_number, payload.last_service_date, payload.next_service_due, payload.equipment_status)
    row = InventoryItem(
        code=next_code(db, CODE_PREFIXES["inventory_item"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        kind=payload.kind.value,
        unit=payload.unit.strip(),
        reorder_level=payload.reorder_level,
        mrp_paise=0 if mrp_paise is None else mrp_paise,
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        requires_prescription=payload.requires_prescription,
        serial_number=payload.serial_number.strip() if payload.serial_number else None,
        last_service_date=payload.last_service_date,
        next_service_due=payload.next_service_due,
        equipment_status=_equipment_status_for(payload.kind.value, payload.equipment_status),
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.create", entity_type="inventory_item", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/inventory-items/{item_id}", response_model=InventoryItemOut)
def update_inventory_item(
    item_id: PositiveId,
    payload: InventoryItemUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    row = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVENTORY_ITEM_NOT_FOUND", "Inventory item not found")
    before = _inv_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.kind is not None:
        row.kind = payload.kind.value
    if payload.unit is not None:
        row.unit = payload.unit.strip()
    if payload.reorder_level is not None:
        row.reorder_level = payload.reorder_level
    new_mrp = _safe_resolve_paise(paise=payload.mrp_paise, rupees=payload.mrp_rupees, label="mrp", required=False)
    if new_mrp is not None:
        row.mrp_paise = new_mrp
    if payload.tax_enabled is not None:
        row.tax_enabled = payload.tax_enabled
    if payload.tax_basis_points is not None:
        row.tax_basis_points = payload.tax_basis_points
    if payload.requires_prescription is not None:
        row.requires_prescription = payload.requires_prescription
    _apply_equipment_update(row, payload)
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.update", entity_type="inventory_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/inventory-items/{item_id}/deactivate", response_model=InventoryItemOut)
def deactivate_inventory_item(
    item_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    row = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVENTORY_ITEM_NOT_FOUND", "Inventory item not found")
    before = _inv_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.deactivate", entity_type="inventory_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 5. Suppliers ----


def _supplier_out(row: Supplier) -> SupplierOut:
    return SupplierOut(
        id=row.id,
        branch_id=row.branch_id,
        name=row.name,
        phone=row.phone,
        email=row.email,
        address=row.address,
        is_active=row.is_active,
    )


@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[SupplierOut]:
    stmt = select(Supplier).where(Supplier.branch_id == ctx.branch_id)
    stmt = _filter_name_q(stmt, Supplier.name, q)
    return [_supplier_out(r) for r in db.scalars(stmt.order_by(Supplier.id.asc())).all()]


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    row = Supplier(
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _supplier_out(row)
    write_audit(db, ctx, action="supplier.create", entity_type="supplier", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: PositiveId,
    payload: SupplierUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    row = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SUPPLIER_NOT_FOUND", "Supplier not found")
    before = _supplier_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.phone is not None:
        row.phone = payload.phone.strip() or None
    if payload.email is not None:
        row.email = payload.email.strip() or None
    if payload.address is not None:
        row.address = payload.address.strip() or None
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _supplier_out(row)
    write_audit(db, ctx, action="supplier.update", entity_type="supplier", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/suppliers/{supplier_id}/deactivate", response_model=SupplierOut)
def deactivate_supplier(
    supplier_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    row = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SUPPLIER_NOT_FOUND", "Supplier not found")
    before = _supplier_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _supplier_out(row)
    write_audit(db, ctx, action="supplier.deactivate", entity_type="supplier", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 6. Lab Tests & Parameters ----


def _lab_test_out(session: Session, row: LabTest) -> LabTestOut:
    params = session.scalars(
        select(LabTestParameter)
        .where(LabTestParameter.test_id == row.id)
        .order_by(LabTestParameter.sort_order.asc(), LabTestParameter.id.asc())
    ).all()
    return LabTestOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        group_name=row.group_name,
        price_paise=row.price_paise,
        price_rupees=paise_to_rupees_str(row.price_paise),
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        sample_type=row.sample_type,
        fasting_required=row.fasting_required,
        turnaround_hours=row.turnaround_hours,
        is_active=row.is_active,
        parameters=[
            LabParameterOut(
                id=p.id,
                test_id=p.test_id,
                name=p.name,
                unit=p.unit,
                ref_low=str(p.ref_low) if p.ref_low is not None else None,
                ref_high=str(p.ref_high) if p.ref_high is not None else None,
                ref_text=p.ref_text,
                sort_order=p.sort_order,
            )
            for p in params
        ],
    )


@router.get("/lab-tests", response_model=list[LabTestOut])
def list_lab_tests(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[LabTestOut]:
    stmt = select(LabTest).where(LabTest.branch_id == ctx.branch_id)
    stmt = _filter_name_q(stmt, LabTest.name, q)
    return [_lab_test_out(db, r) for r in db.scalars(stmt.order_by(LabTest.id.asc())).all()]


@router.post("/lab-tests", response_model=LabTestOut, status_code=status.HTTP_201_CREATED)
def create_lab_test(
    payload: LabTestCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LabTestOut:
    price_paise = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=True)
    row = LabTest(
        code=next_code(db, CODE_PREFIXES["lab_test"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        group_name=payload.group_name.strip() if payload.group_name else None,
        price_paise=price_paise,  # type: ignore[arg-type]
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        sample_type=payload.sample_type.value if payload.sample_type else None,
        fasting_required=bool(payload.fasting_required),
        turnaround_hours=payload.turnaround_hours,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()

    for idx, p in enumerate(payload.parameters):
        if p.ref_low is not None and p.ref_high is not None and p.ref_low > p.ref_high:
            raise FieldValidationError({"parameters": "Lab parameter ref_low must be <= ref_high."})
        db.add(
            LabTestParameter(
                test_id=row.id,
                name=p.name.strip(),
                unit=p.unit.strip() if p.unit else None,
                ref_low=p.ref_low,
                ref_high=p.ref_high,
                ref_text=p.ref_text.strip() if p.ref_text else None,
                sort_order=p.sort_order if p.sort_order else idx,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()
    out = _lab_test_out(db, row)
    write_audit(db, ctx, action="lab_test.create", entity_type="lab_test", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/lab-tests/{test_id}", response_model=LabTestOut)
def update_lab_test(
    test_id: PositiveId,
    payload: LabTestUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LabTestOut:
    row = db.scalar(select(LabTest).where(LabTest.id == test_id, LabTest.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_TEST_NOT_FOUND", "Lab test not found")

    before = _lab_test_out(db, row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.group_name is not None:
        row.group_name = payload.group_name.strip() or None
    new_price = _safe_resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, label="price", required=False)
    if new_price is not None:
        row.price_paise = new_price
    if payload.tax_enabled is not None:
        row.tax_enabled = payload.tax_enabled
    if payload.tax_basis_points is not None:
        row.tax_basis_points = payload.tax_basis_points
    if "sample_type" in payload.model_fields_set:
        row.sample_type = payload.sample_type.value if payload.sample_type else None
    if payload.fasting_required is not None:
        row.fasting_required = payload.fasting_required
    if "turnaround_hours" in payload.model_fields_set:
        row.turnaround_hours = payload.turnaround_hours
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id

    if payload.parameters is not None:
        existing = {
            p.id: p
            for p in db.scalars(select(LabTestParameter).where(LabTestParameter.test_id == row.id)).all()
        }
        kept_ids: set[int] = set()
        for idx, pin in enumerate(payload.parameters):
            if pin.ref_low is not None and pin.ref_high is not None and pin.ref_low > pin.ref_high:
                raise FieldValidationError({"parameters": "Lab parameter ref_low must be <= ref_high."})
            if pin.id and pin.id in existing:
                param = existing[pin.id]
                param.name = pin.name.strip()
                param.unit = pin.unit.strip() if pin.unit else None
                param.ref_low = pin.ref_low
                param.ref_high = pin.ref_high
                param.ref_text = pin.ref_text.strip() if pin.ref_text else None
                param.sort_order = pin.sort_order if pin.sort_order else idx
                param.updated_by_staff_id = ctx.staff_id
                kept_ids.add(pin.id)
            else:
                db.add(
                    LabTestParameter(
                        test_id=row.id,
                        name=pin.name.strip(),
                        unit=pin.unit.strip() if pin.unit else None,
                        ref_low=pin.ref_low,
                        ref_high=pin.ref_high,
                        ref_text=pin.ref_text.strip() if pin.ref_text else None,
                        sort_order=pin.sort_order if pin.sort_order else idx,
                        created_by_staff_id=ctx.staff_id,
                        updated_by_staff_id=ctx.staff_id,
                    )
                )
        for pid, param in existing.items():
            if pid not in kept_ids:
                db.delete(param)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise AppError(
                status.HTTP_409_CONFLICT,
                "PARAMETER_IN_USE",
                "Cannot remove a lab test parameter that already has recorded results",
            ) from exc

    db.flush()
    out = _lab_test_out(db, row)
    write_audit(db, ctx, action="lab_test.update", entity_type="lab_test", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/lab-tests/{test_id}/deactivate", response_model=LabTestOut)
def deactivate_lab_test(
    test_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> LabTestOut:
    row = db.scalar(select(LabTest).where(LabTest.id == test_id, LabTest.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_TEST_NOT_FOUND", "Lab test not found")
    before = _lab_test_out(db, row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _lab_test_out(db, row)
    write_audit(db, ctx, action="lab_test.deactivate", entity_type="lab_test", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 7. Diagnoses (shared) ----


def _diag_out(row: Diagnosis) -> DiagnosisOut:
    return DiagnosisOut(id=row.id, name=row.name, body_region=row.body_region, is_active=row.is_active)


@router.get("/diagnoses", response_model=list[DiagnosisOut])
def list_diagnoses(
    q: str | None = Query(default=None, max_length=100),
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[DiagnosisOut]:
    stmt = select(Diagnosis)
    stmt = _filter_name_q(stmt, Diagnosis.name, q)
    return [_diag_out(r) for r in db.scalars(stmt.order_by(Diagnosis.id.asc())).all()]


@router.post("/diagnoses", response_model=DiagnosisOut, status_code=status.HTTP_201_CREATED)
def create_diagnosis(
    payload: DiagnosisCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosisOut:
    row = Diagnosis(
        name=payload.name.strip(),
        body_region=payload.body_region.strip() if payload.body_region else None,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _diag_out(row)
    write_audit(db, ctx, action="diagnosis.create", entity_type="diagnosis", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/diagnoses/{diag_id}", response_model=DiagnosisOut)
def update_diagnosis(
    diag_id: PositiveId,
    payload: DiagnosisUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosisOut:
    row = db.get(Diagnosis, diag_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DIAGNOSIS_NOT_FOUND", "Diagnosis not found")
    before = _diag_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.body_region is not None:
        row.body_region = payload.body_region.strip() or None
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _diag_out(row)
    write_audit(db, ctx, action="diagnosis.update", entity_type="diagnosis", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/diagnoses/{diag_id}/deactivate", response_model=DiagnosisOut)
def deactivate_diagnosis(
    diag_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosisOut:
    row = db.get(Diagnosis, diag_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DIAGNOSIS_NOT_FOUND", "Diagnosis not found")
    before = _diag_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _diag_out(row)
    write_audit(db, ctx, action="diagnosis.deactivate", entity_type="diagnosis", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 8. Outcome Measures & diagnosis_measure links ----


def _measure_out(session: Session, row: OutcomeMeasure) -> OutcomeMeasureOut:
    diag_ids = list(
        session.scalars(
            select(DiagnosisMeasure.diagnosis_id)
            .where(DiagnosisMeasure.measure_id == row.id)
            .order_by(DiagnosisMeasure.diagnosis_id.asc())
        ).all()
    )
    return OutcomeMeasureOut(
        id=row.id,
        code=row.code,
        name=row.name,
        scale_min=str(row.scale_min) if row.scale_min is not None else None,
        scale_max=str(row.scale_max) if row.scale_max is not None else None,
        direction=row.direction,
        unit=row.unit,
        version=row.version,
        uses_region=row.uses_region,
        uses_side=row.uses_side,
        uses_movement=row.uses_movement,
        keywords=row.keywords,
        is_active=row.is_active,
        diagnosis_ids=diag_ids,
    )


def _sync_diagnosis_links(session: Session, measure_id: int, diagnosis_ids: list[int], staff_id: int) -> None:
    target = set(diagnosis_ids)
    if target:
        found = set(session.scalars(select(Diagnosis.id).where(Diagnosis.id.in_(target))).all())
        if len(found) != len(target):
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_DIAGNOSIS", "One or more diagnosis IDs do not exist")
    existing = session.scalars(select(DiagnosisMeasure).where(DiagnosisMeasure.measure_id == measure_id)).all()
    existing_ids = {link.diagnosis_id for link in existing}
    for link in existing:
        if link.diagnosis_id not in target:
            session.delete(link)
    session.flush()
    for d_id in target - existing_ids:
        session.add(DiagnosisMeasure(diagnosis_id=d_id, measure_id=measure_id, created_by_staff_id=staff_id))


@router.get("/outcome-measures", response_model=list[OutcomeMeasureOut])
def list_outcome_measures(
    q: str | None = Query(default=None, max_length=100),
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[OutcomeMeasureOut]:
    stmt = select(OutcomeMeasure)
    stmt = _filter_name_q(stmt, OutcomeMeasure.name, q)
    return [_measure_out(db, r) for r in db.scalars(stmt.order_by(OutcomeMeasure.id.asc())).all()]


@router.post("/outcome-measures", response_model=OutcomeMeasureOut, status_code=status.HTTP_201_CREATED)
def create_outcome_measure(
    payload: OutcomeMeasureCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> OutcomeMeasureOut:
    if payload.scale_min is not None and payload.scale_max is not None and payload.scale_max <= payload.scale_min:
        raise FieldValidationError({"scale_max": "Scale max must be greater than scale min."})
    row = OutcomeMeasure(
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        scale_min=payload.scale_min,
        scale_max=payload.scale_max,
        direction=payload.direction.value,
        unit=payload.unit.strip() if payload.unit else None,
        version=(payload.version or "1").strip(),
        uses_region=bool(payload.uses_region),
        uses_side=bool(payload.uses_side),
        uses_movement=bool(payload.uses_movement),
        keywords=payload.keywords.strip() if payload.keywords else None,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_MEASURE_CODE", f"Measure code {row.code!r} already exists") from exc

    _sync_diagnosis_links(db, row.id, payload.diagnosis_ids, ctx.staff_id)
    db.flush()
    out = _measure_out(db, row)
    write_audit(db, ctx, action="outcome_measure.create", entity_type="outcome_measure", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/outcome-measures/{measure_id}", response_model=OutcomeMeasureOut)
def update_outcome_measure(
    measure_id: PositiveId,
    payload: OutcomeMeasureUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> OutcomeMeasureOut:
    row = db.get(OutcomeMeasure, measure_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "MEASURE_NOT_FOUND", "Outcome measure not found")
    before = _measure_out(db, row).model_dump()
    if payload.code is not None:
        row.code = payload.code.strip().upper()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.scale_min is not None:
        row.scale_min = payload.scale_min
    if payload.scale_max is not None:
        row.scale_max = payload.scale_max
    if row.scale_min is not None and row.scale_max is not None and row.scale_max <= row.scale_min:
        raise FieldValidationError({"scale_max": "Scale max must be greater than scale min."})
    if payload.direction is not None:
        row.direction = payload.direction.value
    if payload.unit is not None:
        row.unit = payload.unit.strip() or None
    if payload.version is not None:
        row.version = payload.version.strip() or "1"
    for flag in ("uses_region", "uses_side", "uses_movement"):
        if getattr(payload, flag) is not None:
            setattr(row, flag, getattr(payload, flag))
    if "keywords" in payload.model_fields_set:
        row.keywords = payload.keywords.strip() if payload.keywords else None
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_MEASURE_CODE", f"Measure code {row.code!r} already exists") from exc

    if payload.diagnosis_ids is not None:
        _sync_diagnosis_links(db, row.id, payload.diagnosis_ids, ctx.staff_id)
        db.flush()

    out = _measure_out(db, row)
    write_audit(db, ctx, action="outcome_measure.update", entity_type="outcome_measure", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/outcome-measures/{measure_id}/deactivate", response_model=OutcomeMeasureOut)
def deactivate_outcome_measure(
    measure_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> OutcomeMeasureOut:
    row = db.get(OutcomeMeasure, measure_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "MEASURE_NOT_FOUND", "Outcome measure not found")
    before = _measure_out(db, row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _measure_out(db, row)
    write_audit(db, ctx, action="outcome_measure.deactivate", entity_type="outcome_measure", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 9. Vital Ranges ----


def _vital_out(row: VitalRange) -> VitalRangeOut:
    return VitalRangeOut(
        id=row.id,
        vital_key=row.vital_key,
        low=str(row.low),
        high=str(row.high),
        age_min_years=row.age_min_years,
        age_max_years=row.age_max_years,
    )


@router.get("/vital-ranges", response_model=list[VitalRangeOut])
def list_vital_ranges(
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[VitalRangeOut]:
    rows = db.scalars(select(VitalRange).order_by(VitalRange.vital_key.asc(), VitalRange.age_min_years.asc())).all()
    return [_vital_out(r) for r in rows]


@router.post("/vital-ranges", response_model=VitalRangeOut, status_code=status.HTTP_201_CREATED)
def create_vital_range(
    payload: VitalRangeCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> VitalRangeOut:
    if payload.high < payload.low:
        raise FieldValidationError({"high": "High threshold must be greater than or equal to low threshold."})
    if payload.age_max_years < payload.age_min_years:
        raise FieldValidationError({"age_max_years": "Max age must be greater than or equal to min age."})
    row = VitalRange(
        vital_key=payload.vital_key.value,
        low=payload.low,
        high=payload.high,
        age_min_years=payload.age_min_years,
        age_max_years=payload.age_max_years,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _vital_out(row)
    write_audit(db, ctx, action="vital_range.create", entity_type="vital_range", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/vital-ranges/{range_id}", response_model=VitalRangeOut)
def update_vital_range(
    range_id: PositiveId,
    payload: VitalRangeUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> VitalRangeOut:
    row = db.get(VitalRange, range_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "VITAL_RANGE_NOT_FOUND", "Vital range not found")
    before = _vital_out(row).model_dump()
    if payload.vital_key is not None:
        row.vital_key = payload.vital_key.value
    if payload.low is not None:
        row.low = payload.low
    if payload.high is not None:
        row.high = payload.high
    if payload.age_min_years is not None:
        row.age_min_years = payload.age_min_years
    if payload.age_max_years is not None:
        row.age_max_years = payload.age_max_years
    if row.high < row.low:
        raise FieldValidationError({"high": "High threshold must be greater than or equal to low threshold."})
    if row.age_max_years < row.age_min_years:
        raise FieldValidationError({"age_max_years": "Max age must be greater than or equal to min age."})
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _vital_out(row)
    write_audit(db, ctx, action="vital_range.update", entity_type="vital_range", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- 10. Reference Item Dropdown Lists ----


def _ref_out(row: RefItem) -> RefItemOut:
    return RefItemOut(
        id=row.id,
        list_key=row.list_key,
        value=row.value,
        label=row.label,
        sort_order=row.sort_order,
        is_active=row.is_active,
    )


@router.get("/ref-items", response_model=list[RefItemOut])
def list_ref_items(
    list_key: str | None = Query(default=None),
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[RefItemOut]:
    stmt = select(RefItem)
    if list_key and list_key.strip():
        stmt = stmt.where(RefItem.list_key == list_key.strip())
    rows = db.scalars(stmt.order_by(RefItem.list_key.asc(), RefItem.sort_order.asc(), RefItem.id.asc())).all()
    return [_ref_out(r) for r in rows]


@router.post("/ref-items", response_model=RefItemOut, status_code=status.HTTP_201_CREATED)
def create_ref_item(
    payload: RefItemCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RefItemOut:
    row = RefItem(
        list_key=payload.list_key.value,
        value=payload.value.strip(),
        label=payload.label.strip(),
        sort_order=payload.sort_order,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_REF_ITEM",
            f"Value {row.value!r} already exists in {row.list_key!r}",
        ) from exc

    out = _ref_out(row)
    write_audit(db, ctx, action="ref_item.create", entity_type="ref_item", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/ref-items/{item_id}", response_model=RefItemOut)
def update_ref_item(
    item_id: PositiveId,
    payload: RefItemUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RefItemOut:
    row = db.get(RefItem, item_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "REF_ITEM_NOT_FOUND", "Reference item not found")
    before = _ref_out(row).model_dump()
    if payload.label is not None:
        row.label = payload.label.strip()
    if payload.sort_order is not None:
        row.sort_order = payload.sort_order
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _ref_out(row)
    write_audit(db, ctx, action="ref_item.update", entity_type="ref_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/ref-items/{item_id}/deactivate", response_model=RefItemOut)
def deactivate_ref_item(
    item_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RefItemOut:
    row = db.get(RefItem, item_id)
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "REF_ITEM_NOT_FOUND", "Reference item not found")
    before = _ref_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _ref_out(row)
    write_audit(db, ctx, action="ref_item.deactivate", entity_type="ref_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out
