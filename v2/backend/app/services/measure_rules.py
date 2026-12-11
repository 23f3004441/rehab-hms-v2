"""Outcome measure reading rules (DB-2B): observation status, reasons, scale range, and keyword suggestions.

Readings themselves are written by the assessment and session phases; they must call `validate_reading`
so one rule set owns the meaning of Recorded, Not recorded, Not applicable, Unable to assess and Declined.
Suggestions only ever return measures to show; nothing here creates an episode measure.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.validation import FieldValidationError, clean_text
from app.models.catalogues import OutcomeMeasure
from app.models.enums import OBSERVATION_REASON_REQUIRED, BodySide, ObservationStatus, enum_values


@dataclass(frozen=True)
class CleanReading:
    observation_status: str
    value: Decimal | None
    status_reason: str | None
    body_region: str | None
    side: str | None
    movement: str | None
    method: str | None
    measure_version: str


def validate_reading(
    measure: OutcomeMeasure,
    *,
    observation_status: str,
    value: Decimal | int | str | None,
    status_reason: str | None = None,
    body_region: str | None = None,
    side: str | None = None,
    movement: str | None = None,
    method: str | None = None,
) -> CleanReading:
    """Validate strictly, then normalise. Raises FieldValidationError with plain-language messages."""
    errors: dict[str, str] = {}
    if observation_status not in enum_values(ObservationStatus):
        raise FieldValidationError({"observation_status": "Choose a valid observation status."})

    dec: Decimal | None = None
    if observation_status == ObservationStatus.RECORDED.value:
        if value is None or (isinstance(value, str) and not value.strip()):
            errors["value"] = "Enter the measured value, or choose another status such as Not recorded."
        else:
            try:
                dec = Decimal(str(value).strip())
            except Exception:
                errors["value"] = "The value must be a number."
            else:
                if not dec.is_finite():
                    errors["value"] = "The value must be a number."
                elif measure.scale_min is not None and dec < measure.scale_min:
                    errors["value"] = f"{measure.name} cannot be below {measure.scale_min:g}."
                elif measure.scale_max is not None and dec > measure.scale_max:
                    errors["value"] = f"{measure.name} cannot be above {measure.scale_max:g}."
                elif dec.as_tuple().exponent < -2:  # type: ignore[operator]
                    errors["value"] = "Use at most 2 decimal places."
    elif value is not None and not (isinstance(value, str) and not value.strip()):
        errors["value"] = "A value can be entered only when the status is Recorded."

    reason = clean_text(status_reason, min_length=1, max_length=500, allow_newlines=True, required=False, field_label="Reason") if status_reason else None
    if observation_status in OBSERVATION_REASON_REQUIRED:
        if reason is None or len(reason) < 10:
            errors["status_reason"] = "Give a reason of at least 10 characters when the status is Unable to assess or Declined."
    elif reason is not None:
        errors["status_reason"] = "A reason is only kept for Unable to assess or Declined."

    if measure.uses_side:
        if side is None:
            errors["side"] = f"Choose the side for {measure.name}."
        elif side not in enum_values(BodySide):
            errors["side"] = "Choose left, right, both or not applicable."
    elif side not in (None, BodySide.NA.value):
        errors["side"] = f"{measure.name} is not measured per side."
    if measure.uses_region and not (body_region and body_region.strip()):
        errors["body_region"] = f"Choose the body region for {measure.name}."
    if not measure.uses_region and body_region:
        errors["body_region"] = f"{measure.name} is not measured per body region."
    if measure.uses_movement and not (movement and movement.strip()):
        errors["movement"] = f"Choose the movement for {measure.name}."
    if not measure.uses_movement and movement:
        errors["movement"] = f"{measure.name} is not measured per movement."

    if errors:
        raise FieldValidationError(errors)

    return CleanReading(
        observation_status=observation_status,
        value=dec,
        status_reason=reason,
        body_region=body_region.strip() if body_region else None,
        side=side if measure.uses_side else None,
        movement=movement.strip() if movement else None,
        method=method.strip() if method and method.strip() else None,
        measure_version=measure.version,
    )


def suggest_measures(db: Session, text: str, *, limit: int = 8) -> list[OutcomeMeasure]:
    """Active measures whose keywords or name appear in the text, best match first. Never creates anything."""
    haystack = (text or "").lower()
    if not haystack.strip():
        return []
    scored: list[tuple[int, str, OutcomeMeasure]] = []
    for m in db.scalars(select(OutcomeMeasure).where(OutcomeMeasure.is_active.is_(True))).all():
        hits = 0
        for kw in (m.keywords or "").split(","):
            kw = kw.strip().lower()
            if kw and kw in haystack:
                hits += 1
        if m.name.lower() in haystack or m.code.lower() in haystack:
            hits += 2
        if hits:
            scored.append((-hits, m.code, m))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [m for _, _, m in scored[:limit]]
