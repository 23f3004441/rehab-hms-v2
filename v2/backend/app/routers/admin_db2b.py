"""DB-2B admin endpoints: diagnostic centres, therapy templates, equipment due-soon, staff pay components, form options."""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.settings_registry import get_setting
from app.core.validation import MAX_POSITIVE_ID, FieldValidationError, escape_like, validate_search_query
from app.db.codes import CODE_PREFIXES, next_code
from app.db.deps import get_db
from app.models.catalogues import DiagnosticCentre, Exercise, InventoryItem, TherapyTemplate, TherapyTemplateExercise
from app.models.enums import (
    OBSERVATION_REASON_REQUIRED,
    WEEKDAY_KEYS,
    BloodGroup,
    BodySide,
    EmploymentType,
    EquipmentStatus,
    InventoryKind,
    MaritalStatus,
    ObservationStatus,
    PatientPriority,
    PayComponentKind,
    SampleType,
    enum_values,
)
from app.models.foundation import Department, Staff
from app.models.staff_ops import StaffPayComponent
from app.services.measure_rules import suggest_measures
from app.schemas.admin import paise_to_rupees_str
from app.schemas.db2b import (
    DiagnosticCentreCreateRequest,
    DiagnosticCentreOut,
    DiagnosticCentreUpdateRequest,
    EquipmentDueListOut,
    EquipmentDueOut,
    PayComponentOut,
    PayComponentsOut,
    PayComponentsReplaceRequest,
    TemplateExerciseOut,
    TherapyTemplateCreateRequest,
    TherapyTemplateOut,
    TherapyTemplateUpdateRequest,
)

router = APIRouter(dependencies=[Depends(enforce_csrf)])

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]

def _like(stmt, col, q: str | None):
    clean = validate_search_query(q)
    if clean:
        return stmt.where(col.ilike(f"%{escape_like(clean)}%", escape="\\"))
    return stmt


def _labels(vals: tuple[str, ...]) -> list[dict[str, str]]:
    return [{"value": v, "label": v.replace("_", " ").capitalize()} for v in vals]


@router.get("/api/catalogues/db2b-options")
def db2b_options(
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, str]]]:
    """Dropdown options for the DB-2B fields (the screen shows the labels; values come from the server)."""
    departments = db.scalars(
        select(Department).where(Department.branch_id == ctx.branch_id, Department.is_active.is_(True)).order_by(Department.name)
    ).all()
    return {
        "blood_groups": [{"value": v, "label": "Unknown" if v == "unknown" else v} for v in enum_values(BloodGroup)],
        "marital_statuses": _labels(enum_values(MaritalStatus)),
        "priorities": _labels(enum_values(PatientPriority)),
        "equipment_statuses": _labels(enum_values(EquipmentStatus)),
        "sample_types": _labels(enum_values(SampleType)),
        "employment_types": _labels(enum_values(EmploymentType)),
        "weekdays": [{"value": d, "label": d.capitalize()} for d in WEEKDAY_KEYS],
        "pay_component_kinds": _labels(enum_values(PayComponentKind)),
        "observation_statuses": _labels(enum_values(ObservationStatus)),
        "reason_required_statuses": [{"value": v, "label": v.replace("_", " ").capitalize()} for v in OBSERVATION_REASON_REQUIRED],
        "body_sides": _labels(enum_values(BodySide)),
        "departments": [{"value": str(d.id), "label": d.name} for d in departments],
    }


@router.get("/api/outcome-measures/suggest")
def suggest_outcome_measures(
    text: str = Query(default="", max_length=2000),
    ctx: CurrentUser = Depends(require_permission("assessment", "view")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Measures whose keywords appear in the text. Suggestions only; nothing is added to an episode."""
    return [
        {"id": m.id, "code": m.code, "name": m.name, "version": m.version, "unit": m.unit}
        for m in suggest_measures(db, text)
    ]


# ---- Diagnostic centres ----


def _centre_out(row: DiagnosticCentre) -> DiagnosticCentreOut:
    return DiagnosticCentreOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        contact_person=row.contact_person,
        phone=row.phone,
        email=row.email,
        address=row.address,
        is_active=row.is_active,
    )


def _get_centre(db: Session, ctx: CurrentUser, centre_id: int) -> DiagnosticCentre:
    row = db.scalar(
        select(DiagnosticCentre).where(DiagnosticCentre.id == centre_id, DiagnosticCentre.branch_id == ctx.branch_id)
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DIAGNOSTIC_CENTRE_NOT_FOUND", "Diagnostic centre not found")
    return row


def _centre_name_taken(db: Session, ctx: CurrentUser, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(DiagnosticCentre.id).where(
        DiagnosticCentre.branch_id == ctx.branch_id, func.lower(DiagnosticCentre.name) == name.strip().lower()
    )
    if exclude_id is not None:
        stmt = stmt.where(DiagnosticCentre.id != exclude_id)
    return db.scalar(stmt) is not None


@router.get("/api/catalogues/diagnostic-centres", response_model=list[DiagnosticCentreOut])
def list_diagnostic_centres(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[DiagnosticCentreOut]:
    stmt = select(DiagnosticCentre).where(DiagnosticCentre.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(DiagnosticCentre.is_active.is_(True))
    stmt = _like(stmt, DiagnosticCentre.name, q)
    return [_centre_out(r) for r in db.scalars(stmt.order_by(DiagnosticCentre.name.asc(), DiagnosticCentre.id.asc())).all()]


@router.post("/api/catalogues/diagnostic-centres", response_model=DiagnosticCentreOut, status_code=status.HTTP_201_CREATED)
def create_diagnostic_centre(
    payload: DiagnosticCentreCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosticCentreOut:
    if _centre_name_taken(db, ctx, payload.name):
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_DIAGNOSTIC_CENTRE", "A diagnostic centre with this name already exists")
    row = DiagnosticCentre(
        code=next_code(db, CODE_PREFIXES["diagnostic_centre"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        contact_person=payload.contact_person,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _centre_out(row)
    write_audit(db, ctx, action="diagnostic_centre.create", entity_type="diagnostic_centre", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/api/catalogues/diagnostic-centres/{centre_id}", response_model=DiagnosticCentreOut)
def update_diagnostic_centre(
    centre_id: PositiveId,
    payload: DiagnosticCentreUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosticCentreOut:
    row = _get_centre(db, ctx, centre_id)
    before = _centre_out(row).model_dump()
    sent = payload.model_fields_set
    if payload.name is not None:
        if _centre_name_taken(db, ctx, payload.name, exclude_id=row.id):
            raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_DIAGNOSTIC_CENTRE", "A diagnostic centre with this name already exists")
        row.name = payload.name.strip()
    for field in ("contact_person", "phone", "email", "address"):
        if field in sent:
            setattr(row, field, getattr(payload, field))
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _centre_out(row)
    write_audit(db, ctx, action="diagnostic_centre.update", entity_type="diagnostic_centre", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/api/catalogues/diagnostic-centres/{centre_id}/deactivate", response_model=DiagnosticCentreOut)
def deactivate_diagnostic_centre(
    centre_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> DiagnosticCentreOut:
    row = _get_centre(db, ctx, centre_id)
    before = _centre_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _centre_out(row)
    write_audit(db, ctx, action="diagnostic_centre.deactivate", entity_type="diagnostic_centre", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- Therapy templates ----


def _template_out(db: Session, row: TherapyTemplate) -> TherapyTemplateOut:
    lines = db.execute(
        select(TherapyTemplateExercise, Exercise.name)
        .join(Exercise, Exercise.id == TherapyTemplateExercise.exercise_id)
        .where(TherapyTemplateExercise.template_id == row.id)
        .order_by(TherapyTemplateExercise.sort_order.asc(), TherapyTemplateExercise.id.asc())
    ).all()
    return TherapyTemplateOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        body_region=row.body_region,
        note_text=row.note_text,
        modalities=row.modalities,
        is_active=row.is_active,
        exercises=[
            TemplateExerciseOut(exercise_id=t.exercise_id, exercise_name=name, sets=t.sets, reps=t.reps, sort_order=t.sort_order)
            for t, name in lines
        ],
    )


def _get_template(db: Session, ctx: CurrentUser, template_id: int) -> TherapyTemplate:
    row = db.scalar(
        select(TherapyTemplate).where(TherapyTemplate.id == template_id, TherapyTemplate.branch_id == ctx.branch_id)
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "THERAPY_TEMPLATE_NOT_FOUND", "Therapy template not found")
    return row


def _template_name_taken(db: Session, ctx: CurrentUser, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(TherapyTemplate.id).where(
        TherapyTemplate.branch_id == ctx.branch_id, func.lower(TherapyTemplate.name) == name.strip().lower()
    )
    if exclude_id is not None:
        stmt = stmt.where(TherapyTemplate.id != exclude_id)
    return db.scalar(stmt) is not None


def _replace_template_exercises(db: Session, ctx: CurrentUser, template_id: int, items) -> None:
    ids = [i.exercise_id for i in items]
    if len(set(ids)) != len(ids):
        raise FieldValidationError({"exercises": "Each exercise can be added to a template only once."})
    if ids:
        found = {
            r.id: r
            for r in db.scalars(select(Exercise).where(Exercise.id.in_(ids), Exercise.branch_id == ctx.branch_id)).all()
        }
        missing = [i for i in ids if i not in found]
        if missing:
            raise FieldValidationError({"exercises": "One of the chosen exercises does not exist in this centre."})
        inactive = [found[i].name for i in ids if not found[i].is_active]
        if inactive:
            raise FieldValidationError({"exercises": f"Exercise {inactive[0]!r} is inactive. Remove it or reactivate it first."})
    for existing in db.scalars(select(TherapyTemplateExercise).where(TherapyTemplateExercise.template_id == template_id)).all():
        db.delete(existing)
    db.flush()
    for order, item in enumerate(items):
        db.add(
            TherapyTemplateExercise(
                template_id=template_id,
                exercise_id=item.exercise_id,
                sets=item.sets,
                reps=item.reps,
                sort_order=order,
                created_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()


@router.get("/api/catalogues/therapy-templates", response_model=list[TherapyTemplateOut])
def list_therapy_templates(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=True),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[TherapyTemplateOut]:
    stmt = select(TherapyTemplate).where(TherapyTemplate.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(TherapyTemplate.is_active.is_(True))
    stmt = _like(stmt, TherapyTemplate.name, q)
    return [_template_out(db, r) for r in db.scalars(stmt.order_by(TherapyTemplate.name.asc(), TherapyTemplate.id.asc())).all()]


@router.post("/api/catalogues/therapy-templates", response_model=TherapyTemplateOut, status_code=status.HTTP_201_CREATED)
def create_therapy_template(
    payload: TherapyTemplateCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> TherapyTemplateOut:
    if _template_name_taken(db, ctx, payload.name):
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_THERAPY_TEMPLATE", "A template with this name already exists")
    row = TherapyTemplate(
        code=next_code(db, CODE_PREFIXES["therapy_template"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        body_region=payload.body_region,
        note_text=payload.note_text,
        modalities=payload.modalities,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    _replace_template_exercises(db, ctx, row.id, payload.exercises)
    out = _template_out(db, row)
    write_audit(db, ctx, action="therapy_template.create", entity_type="therapy_template", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


@router.put("/api/catalogues/therapy-templates/{template_id}", response_model=TherapyTemplateOut)
def update_therapy_template(
    template_id: PositiveId,
    payload: TherapyTemplateUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> TherapyTemplateOut:
    row = _get_template(db, ctx, template_id)
    before = _template_out(db, row).model_dump()
    sent = payload.model_fields_set
    if payload.name is not None:
        if _template_name_taken(db, ctx, payload.name, exclude_id=row.id):
            raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_THERAPY_TEMPLATE", "A template with this name already exists")
        row.name = payload.name.strip()
    if payload.note_text is not None:
        row.note_text = payload.note_text
    if "body_region" in sent:
        row.body_region = payload.body_region
    if "modalities" in sent:
        row.modalities = payload.modalities
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    if payload.exercises is not None:
        _replace_template_exercises(db, ctx, row.id, payload.exercises)
    out = _template_out(db, row)
    write_audit(db, ctx, action="therapy_template.update", entity_type="therapy_template", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


@router.post("/api/catalogues/therapy-templates/{template_id}/deactivate", response_model=TherapyTemplateOut)
def deactivate_therapy_template(
    template_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> TherapyTemplateOut:
    row = _get_template(db, ctx, template_id)
    before = _template_out(db, row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _template_out(db, row)
    write_audit(db, ctx, action="therapy_template.deactivate", entity_type="therapy_template", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- Equipment maintenance (due soon) ----


@router.get("/api/catalogues/equipment/due-soon", response_model=EquipmentDueListOut)
def equipment_due_soon(
    days: int | None = Query(default=None, ge=1, le=365),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> EquipmentDueListOut:
    """Active equipment that is overdue or due within the window; the window defaults to the branch setting."""
    window = days if days is not None else int(get_setting(db, ctx.branch_id, "equipment_due_soon_days"))
    today = config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone)).date()
    limit = today + timedelta(days=window)
    rows = db.scalars(
        select(InventoryItem)
        .where(
            InventoryItem.branch_id == ctx.branch_id,
            InventoryItem.kind == InventoryKind.EQUIPMENT.value,
            InventoryItem.is_active.is_(True),
            InventoryItem.equipment_status != EquipmentStatus.RETIRED.value,
            InventoryItem.next_service_due.is_not(None),
            InventoryItem.next_service_due <= limit,
        )
        .order_by(InventoryItem.next_service_due.asc(), InventoryItem.id.asc())
    ).all()
    items = []
    for r in rows:
        left = (r.next_service_due - today).days
        items.append(
            EquipmentDueOut(
                id=r.id,
                code=r.code,
                name=r.name,
                serial_number=r.serial_number,
                equipment_status=r.equipment_status,
                last_service_date=r.last_service_date,
                next_service_due=r.next_service_due,
                days_until_due=left,
                state="overdue" if left < 0 else "due_soon",
            )
        )
    return EquipmentDueListOut(today=today, window_days=window, items=items)


# ---- Staff pay components (allowances and default deductions) ----


def _components_out(db: Session, staff_id: int) -> PayComponentsOut:
    rows = db.scalars(
        select(StaffPayComponent)
        .where(StaffPayComponent.staff_id == staff_id, StaffPayComponent.is_active.is_(True))
        .order_by(StaffPayComponent.kind.asc(), StaffPayComponent.name.asc())
    ).all()
    return PayComponentsOut(
        staff_id=staff_id,
        components=[PayComponentOut(id=r.id, kind=r.kind, name=r.name, amount_paise=r.amount_paise, amount_rupees=paise_to_rupees_str(r.amount_paise), is_active=r.is_active) for r in rows],
        total_allowance_paise=sum(r.amount_paise for r in rows if r.kind == PayComponentKind.ALLOWANCE.value),
        total_deduction_paise=sum(r.amount_paise for r in rows if r.kind == PayComponentKind.DEDUCTION.value),
    )


def _staff_or_404(db: Session, staff_id: int) -> Staff:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")
    return staff


@router.get("/api/staff/{staff_id}/pay-components", response_model=PayComponentsOut)
def get_pay_components(
    staff_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> PayComponentsOut:
    _staff_or_404(db, staff_id)
    return _components_out(db, staff_id)


@router.put("/api/staff/{staff_id}/pay-components", response_model=PayComponentsOut)
def replace_pay_components(
    staff_id: PositiveId,
    payload: PayComponentsReplaceRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> PayComponentsOut:
    """Replace the full list of default allowances and deductions (the screen always sends the whole list)."""
    _staff_or_404(db, staff_id)
    seen: set[tuple[str, str]] = set()
    for c in payload.components:
        key = (c.kind.value, c.name.strip().lower())
        if key in seen:
            raise FieldValidationError({"components": f"{c.name!r} is listed twice under the same type."})
        seen.add(key)
    before = _components_out(db, staff_id).model_dump()
    existing = {
        (r.kind, r.name.strip().lower()): r
        for r in db.scalars(select(StaffPayComponent).where(StaffPayComponent.staff_id == staff_id)).all()
    }
    wanted: set[tuple[str, str]] = set()
    for c in payload.components:
        key = (c.kind.value, c.name.strip().lower())
        wanted.add(key)
        row = existing.get(key)
        if row is None:
            db.add(
                StaffPayComponent(
                    staff_id=staff_id,
                    kind=c.kind.value,
                    name=c.name.strip(),
                    amount_paise=c.paise(),
                    is_active=True,
                    created_by_staff_id=ctx.staff_id,
                    updated_by_staff_id=ctx.staff_id,
                )
            )
        else:
            row.name = c.name.strip()
            row.amount_paise = c.paise()
            row.is_active = True
            row.updated_by_staff_id = ctx.staff_id
    for key, row in existing.items():
        if key not in wanted and row.is_active:
            row.is_active = False
            row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _components_out(db, staff_id)
    write_audit(db, ctx, action="staff.pay_components", entity_type="staff", entity_id=staff_id, before=before, after=out.model_dump())
    db.commit()
    return out
