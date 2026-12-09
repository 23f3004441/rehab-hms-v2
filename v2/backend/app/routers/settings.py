"""Branch settings, holidays, and autocorrect configuration APIs."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.validation import MAX_POSITIVE_ID, FieldValidationError
from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.settings_registry import SETTINGS_REGISTRY, get_setting, validate_setting_value
from app.db.deps import get_db
from app.models.foundation import AutocorrectEntry, Holiday, Setting
from app.schemas.auth import OkResponse
from app.schemas.settings import (
    AutocorrectCreateRequest,
    AutocorrectOut,
    AutocorrectUpdateRequest,
    HolidayCreateRequest,
    HolidayOut,
    SettingItemOut,
    SettingUpdateRequest,
)

router = APIRouter(dependencies=[Depends(enforce_csrf)])


@router.get("/api/settings", response_model=list[SettingItemOut])
def list_settings(
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[SettingItemOut]:
    """Return every registered setting key with current branch value or default."""
    rows = {
        row.key: row.value_json
        for row in db.scalars(select(Setting).where(Setting.branch_id == ctx.branch_id)).all()
    }
    return [
        SettingItemOut(
            key=defn.key,
            value=rows.get(defn.key, defn.default),
            value_type=defn.value_type,
            label=defn.label,
            group=defn.group,
            help_text=defn.description,
        )
        for defn in SETTINGS_REGISTRY.values()
    ]


@router.put("/api/settings/{key}", response_model=SettingItemOut)
def update_setting(
    key: str,
    payload: SettingUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> SettingItemOut:
    """Validate against settings_registry, persist setting for branch, and audit."""
    if key not in SETTINGS_REGISTRY:
        raise AppError(status.HTTP_404_NOT_FOUND, "SETTING_NOT_FOUND", f"Unknown setting key: {key}")

    defn = SETTINGS_REGISTRY[key]
    try:
        normalized = validate_setting_value(key, payload.value)
    except ValidationError as exc:
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc = list(err.get("loc") or ())
            if key == "centre_hours" and len(loc) == 1:
                field_path = f"value.{loc[0]}.close"
            elif loc:
                field_path = "value." + ".".join(str(p) for p in loc)
            else:
                field_path = "value"
            fields.setdefault(field_path, str(err.get("msg") or "Invalid setting value.").removeprefix("Value error, "))
        raise FieldValidationError(fields) from exc
    except Exception as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_SETTING_VALUE", str(exc)) from exc

    row = db.scalar(select(Setting).where(Setting.branch_id == ctx.branch_id, Setting.key == key))
    before_val = row.value_json if row is not None else get_setting(db, ctx.branch_id, key)

    if row is None:
        row = Setting(
            branch_id=ctx.branch_id,
            key=key,
            value_json=normalized,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(row)
        db.flush()
    else:
        row.value_json = normalized
        row.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="setting.update",
        entity_type="setting",
        entity_id=row.id,
        before={"key": key, "value": before_val},
        after={"key": key, "value": normalized},
    )
    db.commit()

    return SettingItemOut(
        key=defn.key,
        value=row.value_json,
        value_type=defn.value_type,
        label=defn.label,
        group=defn.group,
        help_text=defn.description,
    )


@router.get("/api/holidays", response_model=list[HolidayOut])
def list_holidays(
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[HolidayOut]:
    rows = db.scalars(
        select(Holiday)
        .where(Holiday.branch_id == ctx.branch_id)
        .order_by(Holiday.holiday_date.asc())
    ).all()
    return [
        HolidayOut(id=h.id, branch_id=h.branch_id, holiday_date=h.holiday_date, name=h.name)
        for h in rows
    ]


@router.post("/api/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: HolidayCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> HolidayOut:
    name = payload.name.strip()
    if not name:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_NAME", "Holiday name is required")
    holiday = Holiday(
        branch_id=ctx.branch_id,
        holiday_date=payload.holiday_date,
        name=name,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(holiday)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_HOLIDAY",
            f"A holiday already exists on {payload.holiday_date.isoformat()}",
        ) from exc

    write_audit(
        db,
        ctx,
        action="holiday.create",
        entity_type="holiday",
        entity_id=holiday.id,
        after={"holiday_date": holiday.holiday_date, "name": holiday.name},
    )
    db.commit()
    return HolidayOut(id=holiday.id, branch_id=holiday.branch_id, holiday_date=holiday.holiday_date, name=holiday.name)


@router.delete("/api/holidays/{holiday_id}", response_model=OkResponse)
def delete_holiday(
    holiday_id: Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)],
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> OkResponse:
    holiday = db.scalar(
        select(Holiday).where(Holiday.id == holiday_id, Holiday.branch_id == ctx.branch_id)
    )
    if holiday is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "HOLIDAY_NOT_FOUND", "Holiday not found")

    before = {"holiday_date": holiday.holiday_date, "name": holiday.name}
    db.delete(holiday)
    write_audit(
        db,
        ctx,
        action="holiday.delete",
        entity_type="holiday",
        entity_id=holiday_id,
        before=before,
    )
    db.commit()
    return OkResponse(ok=True)


@router.get("/api/autocorrect", response_model=list[AutocorrectOut])
def list_autocorrect(
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[AutocorrectOut]:
    rows = db.scalars(
        select(AutocorrectEntry)
        .where(AutocorrectEntry.branch_id == ctx.branch_id)
        .order_by(AutocorrectEntry.typed.asc())
    ).all()
    return [
        AutocorrectOut(id=a.id, branch_id=a.branch_id, typed=a.typed, replacement=a.replacement)
        for a in rows
    ]


@router.post("/api/autocorrect", response_model=AutocorrectOut, status_code=status.HTTP_201_CREATED)
def create_autocorrect(
    payload: AutocorrectCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> AutocorrectOut:
    typed = payload.typed.strip()
    replacement = payload.replacement.strip()
    if not typed or not replacement:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_ENTRY", "Typed and replacement are required")
    row = AutocorrectEntry(
        branch_id=ctx.branch_id,
        typed=typed,
        replacement=replacement,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_AUTOCORRECT", f"Shortcut {typed!r} already exists") from exc

    write_audit(
        db,
        ctx,
        action="autocorrect.create",
        entity_type="autocorrect_entry",
        entity_id=row.id,
        after={"typed": row.typed, "replacement": row.replacement},
    )
    db.commit()
    return AutocorrectOut(id=row.id, branch_id=row.branch_id, typed=row.typed, replacement=row.replacement)


@router.put("/api/autocorrect/{entry_id}", response_model=AutocorrectOut)
def update_autocorrect(
    entry_id: Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)],
    payload: AutocorrectUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> AutocorrectOut:
    row = db.scalar(
        select(AutocorrectEntry).where(
            AutocorrectEntry.id == entry_id,
            AutocorrectEntry.branch_id == ctx.branch_id,
        )
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "AUTOCORRECT_NOT_FOUND", "Autocorrect entry not found")

    before = {"typed": row.typed, "replacement": row.replacement}
    if payload.typed is not None:
        row.typed = payload.typed.strip()
    if payload.replacement is not None:
        row.replacement = payload.replacement.strip()
    row.updated_by_staff_id = ctx.staff_id

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_AUTOCORRECT", f"Shortcut {row.typed!r} already exists") from exc

    write_audit(
        db,
        ctx,
        action="autocorrect.update",
        entity_type="autocorrect_entry",
        entity_id=row.id,
        before=before,
        after={"typed": row.typed, "replacement": row.replacement},
    )
    db.commit()
    return AutocorrectOut(id=row.id, branch_id=row.branch_id, typed=row.typed, replacement=row.replacement)


@router.delete("/api/autocorrect/{entry_id}", response_model=OkResponse)
def delete_autocorrect(
    entry_id: Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)],
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> OkResponse:
    row = db.scalar(
        select(AutocorrectEntry).where(
            AutocorrectEntry.id == entry_id,
            AutocorrectEntry.branch_id == ctx.branch_id,
        )
    )
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "AUTOCORRECT_NOT_FOUND", "Autocorrect entry not found")

    before = {"typed": row.typed, "replacement": row.replacement}
    db.delete(row)
    write_audit(
        db,
        ctx,
        action="autocorrect.delete",
        entity_type="autocorrect_entry",
        entity_id=entry_id,
        before=before,
    )
    db.commit()
    return OkResponse(ok=True)
