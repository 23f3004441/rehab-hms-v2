"""Domain business rules, normalization, duplicate detection, and persistence for Patients."""
from __future__ import annotations

import re
import secrets
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.settings_registry import get_setting
from app.core.validation import (
    FieldValidationError,
    escape_like,
    validate_aadhaar,
    validate_dob,
    validate_other_id,
    validate_phone_person,
    validate_reason,
    validate_search_query,
)
from app.db.codes import CODE_PREFIXES, next_code
from app.models.clinical import Appointment, Episode
from app.models.enums import (
    AllergySeverity,
    EnquiryStatus,
    NoIdBasis,
    PatientPriority,
    PatientStatus,
    RefListKey,
    Sex,
)
from app.models.foundation import AuditLog, Branch, RefItem
from app.models.patients import Enquiry, Patient, PatientAllergy, PatientGuardian
from app.schemas.patients import (
    AllergyInput,
    AllergyOut,
    AllergyUpdateRequest,
    GuardianCreateRequest,
    GuardianInput,
    GuardianOut,
    GuardianUpdateRequest,
    OptionItemOut,
    PatientCreateRequest,
    PatientDetailOut,
    PatientDuplicateCandidateOut,
    PatientDuplicateCheckRequest,
    PatientDuplicateCheckResponse,
    PatientListItemOut,
    PatientOptionsOut,
    PatientPageOut,
    PatientUpdateRequest,
)

_RE_NON_ALNUM_STRICT = re.compile(r"^[A-Za-z0-9]{5,20}$")
_RE_12_DIGITS = re.compile(r"^\d{12}$")
_RE_10_DIGITS = re.compile(r"^\d{10}$")


def branch_today(branch_timezone: str) -> date:
    return utc_now().astimezone(ZoneInfo(branch_timezone)).date()


def calculate_age(dob: date, on_date: date) -> int:
    return on_date.year - dob.year - ((on_date.month, on_date.day) < (dob.month, dob.day))


def age_to_approx_dob(age_years: int, on_date: date) -> date:
    if age_years < 0 or age_years > 120:
        raise FieldValidationError({"age_years": "Age must be between 0 and 120 years."})
    birth_year = max(1900, on_date.year - age_years)
    return date(birth_year, 1, 1)


def resolve_dob(
    dob: date | None,
    age_years: int | None,
    on_date: date,
) -> date:
    if dob is None:
        if age_years is None:
            raise FieldValidationError({"date_of_birth": "Date of birth or approximate age is required."})
        dob = age_to_approx_dob(age_years, on_date)
    try:
        return validate_dob(dob, on_date=on_date)
    except ValueError as exc:
        raise FieldValidationError({"date_of_birth": str(exc)}) from exc


def normalize_phone(raw: str | None) -> str:
    """Normalize Indian mobile number to 10 digits using central phone rules."""
    try:
        return validate_phone_person(raw)
    except ValueError as exc:
        raise FieldValidationError({"phone": str(exc)}) from exc


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    if len(phone) <= 4:
        return "*" * len(phone)
    return ("*" * (len(phone) - 4)) + phone[-4:]


def mask_id(id_number_norm: str | None, raw_id: str | None = None) -> str | None:
    src = id_number_norm or raw_id
    if not src:
        return None
    if len(src) <= 4:
        return "*" * len(src)
    return ("*" * (len(src) - 4)) + src[-4:]


def levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _normalize_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


def names_are_similar(name_a: str, name_b: str) -> bool:
    norm_a = _normalize_name(name_a)
    norm_b = _normalize_name(name_b)
    if not norm_a or not norm_b:
        return False
    tokens_a = norm_a.split()
    tokens_b = norm_b.split()
    if tokens_a and tokens_b and tokens_a[0] == tokens_b[0]:
        return True
    return levenshtein_distance(norm_a, norm_b) <= 2


def compute_dedupe_key(guardian_phone: str, full_name: str, dob: date) -> str:
    clean_name = " ".join(full_name.strip().lower().split())
    return f"{guardian_phone}|{clean_name}|{dob.isoformat()}"


def _active_ref_map(db: Session, list_key: str) -> dict[str, str]:
    rows = db.scalars(
        select(RefItem)
        .where(RefItem.list_key == list_key, RefItem.is_active.is_(True))
        .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
    ).all()
    return {row.value.strip().lower(): row.value for row in rows}


def _resolve_ref_value(db: Session, list_key: str, raw_value: str | None, *, field_label: str) -> str:
    if raw_value is None or not raw_value.strip():
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_REFERENCE_VALUE", f"{field_label} is required")
    ref_map = _active_ref_map(db, list_key)
    matched = ref_map.get(raw_value.strip().lower())
    if matched is None:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_REFERENCE_VALUE",
            f"Unknown or inactive {field_label}: {raw_value.strip()!r}",
        )
    return matched


def normalize_identity(
    db: Session,
    *,
    is_adult: bool,
    id_type_value: str | None,
    id_number: str | None,
    no_id_basis: str | None,
    guardians: list[dict[str, Any]],
    full_name: str,
    dob: date,
) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """Return (id_type_value, id_number, id_number_norm, no_id_basis, dedupe_key)."""
    clean_type = id_type_value.strip() if id_type_value else ""
    clean_num = id_number.strip() if id_number else ""
    clean_basis = no_id_basis.strip() if no_id_basis else ""

    if is_adult and clean_basis:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "ADULT_NO_ID_FORBIDDEN",
            "Adults cannot register without an identity document",
        )

    has_any_id = bool(clean_type or clean_num)
    if is_adult and (not clean_type or not clean_num):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "IDENTITY_REQUIRED",
            "ID type and ID number are required for adult patients",
        )

    if not is_adult and not has_any_id:
        if clean_basis and clean_basis != NoIdBasis.CHILD_WITH_GUARDIAN.value:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_NO_ID_BASIS",
                "Invalid no_id_basis value",
            )
        if not guardians:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "GUARDIAN_REQUIRED",
                "Patients under 18 require at least one guardian",
            )
        primary = next((g for g in guardians if g["is_primary"]), guardians[0])
        return (
            None,
            None,
            None,
            NoIdBasis.CHILD_WITH_GUARDIAN.value,
            compute_dedupe_key(primary["phone"], full_name, dob),
        )

    if bool(clean_type) != bool(clean_num):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "IDENTITY_INCOMPLETE",
            "Both ID type and ID number must be supplied together",
        )

    canonical_type = _resolve_ref_value(db, RefListKey.ID_TYPE.value, clean_type, field_label="ID type")
    try:
        if canonical_type.lower() == "aadhaar":
            clean_num, norm = validate_aadhaar(clean_num)
        else:
            clean_num, norm = validate_other_id(clean_num)
    except ValueError as exc:
        raise FieldValidationError({"id_number": str(exc)}) from exc

    return canonical_type, clean_num, norm, None, None


def _validate_guardians_for_create(
    db: Session,
    *,
    is_adult: bool,
    guardians_in: list[GuardianInput],
) -> list[dict[str, Any]]:
    if not is_adult and not guardians_in:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "GUARDIAN_REQUIRED",
            "Patients under 18 require at least one guardian",
        )
    if not guardians_in:
        return []

    parsed: list[dict[str, Any]] = []
    primary_count = 0
    for item in guardians_in:
        clean_name = item.name.strip()
        if not clean_name:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_GUARDIAN",
                "Guardian name is required",
            )
        norm_phone = normalize_phone(item.phone)
        rel = _resolve_ref_value(
            db,
            RefListKey.GUARDIAN_RELATIONSHIP.value,
            item.relationship_value,
            field_label="guardian relationship",
        )
        if item.is_primary:
            primary_count += 1
        parsed.append(
            {
                "name": clean_name,
                "phone": norm_phone,
                "relationship_value": rel,
                "is_primary": bool(item.is_primary),
            }
        )

    if primary_count > 1:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "MULTIPLE_PRIMARY_GUARDIANS",
            "Only one guardian can be marked primary",
        )
    if primary_count == 0:
        parsed[0]["is_primary"] = True
    return parsed


def _candidate_out(patient: Patient, on_date: date) -> PatientDuplicateCandidateOut:
    return PatientDuplicateCandidateOut(
        id=patient.id,
        code=patient.code,
        full_name=patient.full_name,
        age=calculate_age(patient.date_of_birth, on_date),
        dob_is_approximate=patient.dob_is_approximate,
        sex=patient.sex,
        masked_phone=mask_phone(patient.phone),
        status=patient.status,
    )


def _find_exact_existing_patient(
    db: Session,
    *,
    id_type_value: str | None,
    id_number_norm: str | None,
    dedupe_key: str | None,
    exclude_patient_id: int | None = None,
) -> Patient | None:
    if id_type_value and id_number_norm:
        stmt = select(Patient).where(
            func.lower(Patient.id_type_value) == id_type_value.lower(),
            Patient.id_number_norm == id_number_norm,
        )
        if exclude_patient_id is not None:
            stmt = stmt.where(Patient.id != exclude_patient_id)
        found = db.scalar(stmt)
        if found is not None:
            return found

    if dedupe_key:
        stmt = select(Patient).where(Patient.dedupe_key == dedupe_key)
        if exclude_patient_id is not None:
            stmt = stmt.where(Patient.id != exclude_patient_id)
        found = db.scalar(stmt)
        if found is not None:
            return found

    return None


def _find_possible_duplicates(
    db: Session,
    *,
    phone_norm: str,
    full_name: str,
    exclude_id: int | None = None,
) -> list[Patient]:
    stmt = (
        select(Patient)
        .where(Patient.phone == phone_norm)
        .order_by(Patient.id.desc())
    )
    if exclude_id is not None:
        stmt = stmt.where(Patient.id != exclude_id)
    matches: list[Patient] = []
    for row in db.scalars(stmt).all():
        if names_are_similar(full_name, row.full_name):
            matches.append(row)
            if len(matches) == 5:
                break
    return matches


def get_patient_options(db: Session) -> PatientOptionsOut:
    def _ref_list(key: str) -> list[OptionItemOut]:
        rows = db.scalars(
            select(RefItem)
            .where(RefItem.list_key == key, RefItem.is_active.is_(True))
            .order_by(RefItem.sort_order.asc(), RefItem.id.asc())
        ).all()
        return [OptionItemOut(value=r.value, label=r.label) for r in rows]

    return PatientOptionsOut(
        id_types=_ref_list(RefListKey.ID_TYPE.value),
        referral_sources=_ref_list(RefListKey.REFERRAL_SOURCE.value),
        guardian_relationships=_ref_list(RefListKey.GUARDIAN_RELATIONSHIP.value),
        sexes=[OptionItemOut(value=s.value, label=s.value.capitalize()) for s in Sex],
        allergy_severities=[
            OptionItemOut(value=a.value, label=a.value.capitalize()) for a in AllergySeverity
        ],
        enquiry_statuses=[
            OptionItemOut(value=e.value, label=e.value.replace("_", " ").capitalize())
            for e in EnquiryStatus
        ],
        patient_statuses=[
            OptionItemOut(value=s.value, label=s.value.capitalize())
            for s in PatientStatus
        ],
    )


def check_patient_duplicates(
    db: Session,
    ctx: CurrentUser,
    payload: PatientDuplicateCheckRequest,
) -> PatientDuplicateCheckResponse:
    on_date = branch_today(ctx.branch_timezone)
    existing: Patient | None = None

    if payload.id_type_value and payload.id_number:
        try:
            ref_type = _resolve_ref_value(
                db, RefListKey.ID_TYPE.value, payload.id_type_value, field_label="ID type"
            )
            if ref_type.lower() == "aadhaar":
                _, norm = validate_aadhaar(payload.id_number)
            else:
                _, norm = validate_other_id(payload.id_number)
            existing = _find_exact_existing_patient(
                db, id_type_value=ref_type, id_number_norm=norm, dedupe_key=None
            )
        except (AppError, ValueError):
            pass

    if existing is None and payload.full_name and (payload.date_of_birth or payload.age_years is not None) and payload.guardians:
        try:
            dob = resolve_dob(payload.date_of_birth, payload.age_years, on_date)
            if calculate_age(dob, on_date) < 18:
                primary = next((g for g in payload.guardians if g.is_primary), payload.guardians[0])
                g_phone = normalize_phone(primary.phone)
                dkey = compute_dedupe_key(g_phone, payload.full_name, dob)
                existing = _find_exact_existing_patient(
                    db, id_type_value=None, id_number_norm=None, dedupe_key=dkey
                )
        except AppError:
            pass

    possibles: list[Patient] = []
    if payload.phone and payload.full_name and payload.full_name.strip():
        try:
            phone_norm = normalize_phone(payload.phone)
            possibles = _find_possible_duplicates(
                db,
                phone_norm=phone_norm,
                full_name=payload.full_name,
                exclude_id=existing.id if existing else None,
            )
        except AppError:
            pass

    return PatientDuplicateCheckResponse(
        already_registered=_candidate_out(existing, on_date) if existing else None,
        possible_duplicates=[_candidate_out(p, on_date) for p in possibles],
    )


def _guardian_out(row: PatientGuardian) -> GuardianOut:
    return GuardianOut(
        id=row.id,
        patient_id=row.patient_id,
        name=row.name,
        phone=row.phone,
        relationship_value=row.relationship_value,
        is_primary=row.is_primary,
        is_active=row.is_active,
        deactivated_at=row.deactivated_at,
        deactivated_by_staff_id=row.deactivated_by_staff_id,
    )


def _allergy_out(row: PatientAllergy) -> AllergyOut:
    return AllergyOut(
        id=row.id,
        patient_id=row.patient_id,
        substance=row.substance,
        reaction=row.reaction,
        severity=row.severity,
        recorded_by_staff_id=row.recorded_by_staff_id,
        is_active=row.is_active,
    )


def _patient_snapshot(patient: Patient) -> dict[str, Any]:
    return {
        "code": patient.code,
        "full_name": patient.full_name,
        "date_of_birth": patient.date_of_birth.isoformat(),
        "dob_is_approximate": patient.dob_is_approximate,
        "sex": patient.sex,
        "phone": patient.phone,
        "address_line": patient.address_line,
        "city": patient.city,
        "state": patient.state,
        "pincode": patient.pincode,
        "home_branch_id": patient.home_branch_id,
        "id_type_value": patient.id_type_value,
        "id_number": patient.id_number,
        "id_number_norm": patient.id_number_norm,
        "no_id_basis": patient.no_id_basis,
        "referral_source_value": patient.referral_source_value,
        "referred_by": patient.referred_by,
        "email": patient.email,
        "blood_group": patient.blood_group,
        "marital_status": patient.marital_status,
        "priority": patient.priority,
        "referring_doctor": patient.referring_doctor,
        "referral_centre": patient.referral_centre,
        "known_conditions": patient.known_conditions,
        "status": patient.status,
        "deactivated_reason": patient.deactivated_reason,
    }


def _apply_extras_update(patient: Patient, payload, fields_set: set[str]) -> None:
    """Apply the DB-2B optional fields that were sent (a sent null clears the field, except priority)."""
    if "email" in fields_set:
        patient.email = payload.email.strip().lower() if payload.email else None
    if "blood_group" in fields_set:
        patient.blood_group = payload.blood_group.value if payload.blood_group else None
    if "marital_status" in fields_set:
        patient.marital_status = payload.marital_status.value if payload.marital_status else None
    if "priority" in fields_set and payload.priority is not None:
        patient.priority = payload.priority.value
    for name in ("referring_doctor", "referral_centre", "known_conditions"):
        if name in fields_set:
            value = getattr(payload, name)
            setattr(patient, name, value.strip() if value else None)


def build_patient_detail(
    db: Session,
    patient: Patient,
    *,
    branch_timezone: str,
    include_inactive_guardians: bool = False,
) -> PatientDetailOut:
    on_date = branch_today(branch_timezone)
    branch = db.get(Branch, patient.home_branch_id)
    guardian_stmt = select(PatientGuardian).where(PatientGuardian.patient_id == patient.id)
    if not include_inactive_guardians:
        guardian_stmt = guardian_stmt.where(PatientGuardian.is_active.is_(True))
    guardians = db.scalars(
        guardian_stmt.order_by(
            PatientGuardian.is_active.desc(),
            PatientGuardian.is_primary.desc(),
            PatientGuardian.id.asc(),
        )
    ).all()
    allergies = db.scalars(
        select(PatientAllergy)
        .where(PatientAllergy.patient_id == patient.id)
        .order_by(PatientAllergy.is_active.desc(), PatientAllergy.id.asc())
    ).all()
    has_severe = any(
        a.is_active and a.severity == AllergySeverity.SEVERE.value for a in allergies
    )
    return PatientDetailOut(
        id=patient.id,
        code=patient.code,
        full_name=patient.full_name,
        date_of_birth=patient.date_of_birth,
        dob_is_approximate=patient.dob_is_approximate,
        age=calculate_age(patient.date_of_birth, on_date),
        sex=patient.sex,
        phone=patient.phone,
        address_line=patient.address_line,
        city=patient.city,
        state=patient.state,
        pincode=patient.pincode,
        home_branch_id=patient.home_branch_id,
        home_branch_name=branch.name if branch else None,
        id_type_value=patient.id_type_value,
        id_number=patient.id_number,
        id_number_norm=patient.id_number_norm,
        no_id_basis=patient.no_id_basis,
        referral_source_value=patient.referral_source_value,
        referred_by=patient.referred_by,
        email=patient.email,
        blood_group=patient.blood_group,
        marital_status=patient.marital_status,
        priority=patient.priority,
        referring_doctor=patient.referring_doctor,
        referral_centre=patient.referral_centre,
        known_conditions=patient.known_conditions,
        status=PatientStatus(patient.status),
        deactivated_reason=patient.deactivated_reason,
        registered_at=patient.registered_at,
        registered_by_staff_id=patient.registered_by_staff_id,
        has_severe_allergy=has_severe,
        guardians=[_guardian_out(g) for g in guardians],
        allergies=[_allergy_out(a) for a in allergies],
    )


def register_patient(
    db: Session,
    ctx: CurrentUser,
    payload: PatientCreateRequest,
) -> PatientDetailOut:
    on_date = branch_today(ctx.branch_timezone)
    clean_name = " ".join(payload.full_name.strip().split())
    clean_addr = payload.address_line.strip()
    clean_city = payload.city.strip()
    if not clean_name or not clean_addr or not clean_city:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REQUIRED_FIELDS_MISSING",
            "Full name, address line, and city are required",
        )

    dob = resolve_dob(payload.date_of_birth, payload.age_years, on_date)
    age = calculate_age(dob, on_date)
    is_adult = age >= 18
    norm_phone = normalize_phone(payload.phone)

    parsed_guardians = _validate_guardians_for_create(
        db, is_adult=is_adult, guardians_in=payload.guardians
    )

    id_type_val, id_num_raw, id_num_norm, no_id_basis, dedupe_key = normalize_identity(
        db,
        is_adult=is_adult,
        id_type_value=payload.id_type_value,
        id_number=payload.id_number,
        no_id_basis=payload.no_id_basis,
        guardians=parsed_guardians,
        full_name=clean_name,
        dob=dob,
    )

    referral_source_val: str | None = None
    if payload.referral_source_value and payload.referral_source_value.strip():
        referral_source_val = _resolve_ref_value(
            db,
            RefListKey.REFERRAL_SOURCE.value,
            payload.referral_source_value,
            field_label="referral source",
        )

    validated_allergies: list[dict[str, Any]] = []
    for item in payload.allergies:
        sub = item.substance.strip()
        if not sub:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_ALLERGY",
                "Allergy substance cannot be blank",
            )
        validated_allergies.append(
            {
                "substance": sub,
                "reaction": item.reaction.strip() if item.reaction else None,
                "severity": item.severity.value,
            }
        )

    existing = _find_exact_existing_patient(
        db,
        id_type_value=id_type_val,
        id_number_norm=id_num_norm,
        dedupe_key=dedupe_key,
    )
    if existing is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_REGISTERED",
            "This patient is already registered",
            extra={"patient": _candidate_out(existing, on_date).model_dump()},
        )

    possibles = _find_possible_duplicates(db, phone_norm=norm_phone, full_name=clean_name)
    if possibles and not payload.confirm_not_duplicate:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "POSSIBLE_DUPLICATE",
            "Possible duplicate patient found",
            extra={"candidates": [_candidate_out(p, on_date).model_dump() for p in possibles]},
        )

    enquiry: Enquiry | None = None
    if payload.enquiry_id is not None:
        enquiry = db.get(Enquiry, payload.enquiry_id)
        if enquiry is None or enquiry.branch_id != ctx.branch_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "ENQUIRY_NOT_FOUND", "Enquiry not found")
        if enquiry.status == EnquiryStatus.CONVERTED.value:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ENQUIRY_ALREADY_CONVERTED",
                "Enquiry is already converted to a patient",
            )

    now = utc_now()
    is_approx_dob = bool(
        (payload.date_of_birth is None and payload.age_years is not None)
        or payload.dob_is_approximate
    )
    patient = Patient(
        code=next_code(db, CODE_PREFIXES["patient"]),
        full_name=clean_name,
        date_of_birth=dob,
        dob_is_approximate=is_approx_dob,
        sex=payload.sex.value,
        phone=norm_phone,
        address_line=clean_addr,
        city=clean_city,
        state=payload.state.strip() if payload.state else None,
        pincode=payload.pincode.strip() if payload.pincode else None,
        home_branch_id=ctx.branch_id,
        id_type_value=id_type_val,
        id_number=id_num_raw,
        id_number_norm=id_num_norm,
        no_id_basis=no_id_basis,
        dedupe_key=dedupe_key,
        referral_source_value=referral_source_val,
        referred_by=payload.referred_by.strip() if payload.referred_by else None,
        email=payload.email.strip().lower() if payload.email else None,
        blood_group=payload.blood_group.value if payload.blood_group else None,
        marital_status=payload.marital_status.value if payload.marital_status else None,
        priority=payload.priority.value if payload.priority else PatientPriority.NORMAL.value,
        referring_doctor=payload.referring_doctor.strip() if payload.referring_doctor else None,
        referral_centre=payload.referral_centre.strip() if payload.referral_centre else None,
        known_conditions=payload.known_conditions.strip() if payload.known_conditions else None,
        qr_token=secrets.token_urlsafe(32),
        status=PatientStatus.ACTIVE.value,
        registered_at=now,
        registered_by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(patient)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        race_match = _find_exact_existing_patient(
            db,
            id_type_value=id_type_val,
            id_number_norm=id_num_norm,
            dedupe_key=dedupe_key,
        )
        if race_match is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ALREADY_REGISTERED",
                "This patient is already registered",
                extra={"patient": _candidate_out(race_match, on_date).model_dump()},
            ) from exc
        raise AppError(status.HTTP_409_CONFLICT, "PATIENT_CONFLICT", "Patient record conflict") from exc

    for g in parsed_guardians:
        db.add(
            PatientGuardian(
                patient_id=patient.id,
                name=g["name"],
                phone=g["phone"],
                relationship_value=g["relationship_value"],
                is_primary=g["is_primary"],
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )

    for a in validated_allergies:
        db.add(
            PatientAllergy(
                patient_id=patient.id,
                substance=a["substance"],
                reaction=a["reaction"],
                severity=a["severity"],
                recorded_by_staff_id=ctx.staff_id,
                is_active=True,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )

    if enquiry is not None:
        before_enq = {"status": enquiry.status, "converted_patient_id": enquiry.converted_patient_id}
        enquiry.status = EnquiryStatus.CONVERTED.value
        enquiry.converted_patient_id = patient.id
        enquiry.updated_by_staff_id = ctx.staff_id
        write_audit(
            db,
            ctx,
            action="enquiry.convert",
            entity_type="enquiry",
            entity_id=enquiry.id,
            before=before_enq,
            after={"status": enquiry.status, "converted_patient_id": patient.id},
            patient_id=patient.id,
        )

    write_audit(
        db,
        ctx,
        action="patient_registered",
        entity_type="patient",
        entity_id=patient.id,
        after=_patient_snapshot(patient),
        patient_id=patient.id,
    )

    if payload.confirm_not_duplicate and possibles:
        write_audit(
            db,
            ctx,
            action="registration_duplicate_override",
            entity_type="patient",
            entity_id=patient.id,
            after={
                "patient_code": patient.code,
                "candidate_ids": [p.id for p in possibles],
            },
            patient_id=patient.id,
        )

    db.commit()
    return build_patient_detail(db, patient, branch_timezone=ctx.branch_timezone)


def _not_yet_booked_expr(cutoff: datetime):
    return (
        (Patient.registered_at <= cutoff)
        & (~exists(select(Appointment.id).where(Appointment.patient_id == Patient.id)))
        & (~exists(select(Episode.id).where(Episode.patient_id == Patient.id)))
    )


def list_patients(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    status_filter: PatientStatus | None = None,
    not_yet_booked: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> PatientPageOut:
    scope_clause = visible_patient_filter(ctx)
    flag_days = int(get_setting(db, ctx.branch_id, "unattended_registration_flag_days"))
    cutoff = utc_now() - timedelta(days=flag_days)
    nyb_expr = _not_yet_booked_expr(cutoff)

    filters: list[Any] = [scope_clause]
    if status_filter is not None:
        filters.append(Patient.status == status_filter.value)
    if not_yet_booked:
        filters.append(nyb_expr)

    clean_q = validate_search_query(q)
    if clean_q:
        esc = escape_like(clean_q)
        pattern = f"%{esc}%"
        search_terms = [
            Patient.full_name.ilike(pattern, escape="\\"),
            Patient.code.ilike(pattern, escape="\\"),
        ]
        digits = re.sub(r"\D+", "", clean_q)
        if digits:
            search_terms.append(Patient.phone.ilike(f"%{digits}%", escape="\\"))
        alnum = re.sub(r"[\s-]+", "", clean_q).upper()
        if alnum:
            search_terms.append(Patient.id_number_norm.ilike(f"%{escape_like(alnum)}", escape="\\"))
        filters.append(or_(*search_terms))

    total = int(db.scalar(select(func.count(Patient.id)).where(*filters)) or 0)
    nyb_count = int(db.scalar(select(func.count(Patient.id)).where(scope_clause, nyb_expr)) or 0)

    stmt = (
        select(Patient, nyb_expr.label("is_nyb"))
        .where(*filters)
        .order_by(Patient.registered_at.desc(), Patient.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).all()
    patient_ids = [p.id for p, _ in rows]

    severe_ids: set[int] = set()
    if patient_ids:
        severe_ids = set(
            db.scalars(
                select(PatientAllergy.patient_id)
                .where(
                    PatientAllergy.patient_id.in_(patient_ids),
                    PatientAllergy.is_active.is_(True),
                    PatientAllergy.severity == AllergySeverity.SEVERE.value,
                )
                .distinct()
            ).all()
        )

    on_date = branch_today(ctx.branch_timezone)
    items = [
        PatientListItemOut(
            id=p.id,
            code=p.code,
            full_name=p.full_name,
            age=calculate_age(p.date_of_birth, on_date),
            dob_is_approximate=p.dob_is_approximate,
            sex=p.sex,
            masked_phone=mask_phone(p.phone),
            masked_id=mask_id(p.id_number_norm, p.id_number),
            id_type_value=p.id_type_value,
            city=p.city,
            status=p.status,
            registered_at=p.registered_at,
            not_yet_booked=bool(is_nyb),
            has_severe_allergy=p.id in severe_ids,
        )
        for p, is_nyb in rows
    ]
    return PatientPageOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        not_yet_booked_count=nyb_count,
    )


def get_patient_in_scope(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")

    in_scope = db.scalar(
        select(Patient.id).where(Patient.id == patient_id, visible_patient_filter(ctx))
    )
    if in_scope is None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "OUT_OF_SCOPE",
            "Patient is outside your assigned patients",
            extra={"can_break_glass": ctx.has_scope("patients.break_glass")},
        )
    return patient


def get_patient_detail(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    *,
    include_inactive_guardians: bool = False,
) -> PatientDetailOut:
    patient = get_patient_in_scope(db, ctx, patient_id)

    throttle_cutoff = utc_now() - timedelta(minutes=10)
    recent_view = db.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "patient_viewed",
            AuditLog.staff_id == ctx.staff_id,
            AuditLog.patient_id == patient.id,
            AuditLog.at >= throttle_cutoff,
        )
    )
    if recent_view is None:
        write_audit(
            db,
            ctx,
            action="patient_viewed",
            entity_type="patient",
            entity_id=patient.id,
            patient_id=patient.id,
        )
        db.commit()

    return build_patient_detail(
        db,
        patient,
        branch_timezone=ctx.branch_timezone,
        include_inactive_guardians=include_inactive_guardians,
    )


def _active_guardians(db: Session, patient_id: int) -> list[PatientGuardian]:
    return list(
        db.scalars(
            select(PatientGuardian)
            .where(PatientGuardian.patient_id == patient_id, PatientGuardian.is_active.is_(True))
            .order_by(PatientGuardian.is_primary.desc(), PatientGuardian.id.asc())
        ).all()
    )


def update_patient(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    payload: PatientUpdateRequest,
) -> PatientDetailOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    on_date = branch_today(ctx.branch_timezone)
    before = _patient_snapshot(patient)

    fields_set = payload.model_fields_set
    new_name = " ".join(payload.full_name.strip().split()) if "full_name" in fields_set and payload.full_name is not None else patient.full_name
    new_dob = payload.date_of_birth if "date_of_birth" in fields_set and payload.date_of_birth is not None else patient.date_of_birth
    new_sex = payload.sex.value if "sex" in fields_set and payload.sex is not None else patient.sex
    new_phone = normalize_phone(payload.phone) if "phone" in fields_set and payload.phone is not None else patient.phone
    new_addr = payload.address_line.strip() if "address_line" in fields_set and payload.address_line is not None else patient.address_line
    new_city = payload.city.strip() if "city" in fields_set and payload.city is not None else patient.city
    new_state = (payload.state.strip() or None) if "state" in fields_set and payload.state is not None else (None if "state" in fields_set else patient.state)
    new_pincode = (payload.pincode.strip() or None) if "pincode" in fields_set and payload.pincode is not None else (None if "pincode" in fields_set else patient.pincode)

    if not new_name or not new_addr or not new_city:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REQUIRED_FIELDS_MISSING",
            "Full name, address line, and city cannot be blank",
        )
    if new_dob > on_date or new_dob.year < 1900:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_DATE_OF_BIRTH",
            "Date of birth cannot be in the future or before 1900",
        )

    new_ref_source = patient.referral_source_value
    if "referral_source_value" in fields_set:
        if payload.referral_source_value and payload.referral_source_value.strip():
            new_ref_source = _resolve_ref_value(
                db, RefListKey.REFERRAL_SOURCE.value, payload.referral_source_value, field_label="referral source"
            )
        else:
            new_ref_source = None

    new_referred_by = (
        (payload.referred_by.strip() or None) if payload.referred_by is not None else None
    ) if "referred_by" in fields_set else patient.referred_by

    req_id_type = payload.id_type_value if "id_type_value" in fields_set else patient.id_type_value
    req_id_num = payload.id_number if "id_number" in fields_set else patient.id_number

    active_guardians = _active_guardians(db, patient.id)
    guardian_dicts = [
        {
            "name": g.name,
            "phone": g.phone,
            "relationship_value": g.relationship_value,
            "is_primary": g.is_primary,
        }
        for g in active_guardians
    ]
    is_adult = calculate_age(new_dob, on_date) >= 18
    id_type_val, id_num_raw, id_num_norm, no_id_basis, dedupe_key = normalize_identity(
        db,
        is_adult=is_adult,
        id_type_value=req_id_type,
        id_number=req_id_num,
        no_id_basis=None if (req_id_type or req_id_num) else patient.no_id_basis,
        guardians=guardian_dicts,
        full_name=new_name,
        dob=new_dob,
    )

    id_or_dob_changed = (
        new_dob != patient.date_of_birth
        or (id_type_val or "").lower() != (patient.id_type_value or "").lower()
        or id_num_norm != patient.id_number_norm
        or id_num_raw != patient.id_number
    )
    clean_reason = payload.reason.strip() if payload.reason else None
    if id_or_dob_changed:
        try:
            clean_reason = validate_reason(payload.reason, min_length=10, max_length=2000, required=True)
        except ValueError as exc:
            raise FieldValidationError({"reason": str(exc)}) from exc

    existing = _find_exact_existing_patient(
        db,
        id_type_value=id_type_val,
        id_number_norm=id_num_norm,
        dedupe_key=dedupe_key,
        exclude_patient_id=patient.id,
    )
    if existing is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_REGISTERED",
            "Another patient is already registered with this identity",
            extra={"patient": _candidate_out(existing, on_date).model_dump()},
        )

    if "dob_is_approximate" in fields_set and payload.dob_is_approximate is not None:
        new_dob_approx = bool(payload.dob_is_approximate)
    elif "date_of_birth" in fields_set and payload.date_of_birth is not None and payload.date_of_birth != patient.date_of_birth:
        new_dob_approx = False
    else:
        new_dob_approx = patient.dob_is_approximate

    patient.full_name = new_name
    patient.date_of_birth = new_dob
    patient.dob_is_approximate = new_dob_approx
    patient.sex = new_sex
    patient.phone = new_phone
    patient.address_line = new_addr
    patient.city = new_city
    patient.state = new_state
    patient.pincode = new_pincode
    patient.id_type_value = id_type_val
    patient.id_number = id_num_raw
    patient.id_number_norm = id_num_norm
    patient.no_id_basis = no_id_basis
    patient.dedupe_key = dedupe_key
    patient.referral_source_value = new_ref_source
    patient.referred_by = new_referred_by
    _apply_extras_update(patient, payload, fields_set)
    patient.updated_by_staff_id = ctx.staff_id

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        race_match = _find_exact_existing_patient(
            db,
            id_type_value=id_type_val,
            id_number_norm=id_num_norm,
            dedupe_key=dedupe_key,
            exclude_patient_id=patient_id,
        )
        if race_match is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ALREADY_REGISTERED",
                "Another patient is already registered with this identity",
                extra={"patient": _candidate_out(race_match, on_date).model_dump()},
            ) from exc
        raise AppError(status.HTTP_409_CONFLICT, "PATIENT_CONFLICT", "Patient record conflict") from exc

    after = _patient_snapshot(patient)
    write_audit(
        db,
        ctx,
        action="patient.update",
        entity_type="patient",
        entity_id=patient.id,
        before=before,
        after=after,
        patient_id=patient.id,
        reason=clean_reason,
    )
    db.commit()
    return build_patient_detail(db, patient, branch_timezone=ctx.branch_timezone)


def _sync_child_dedupe_key(db: Session, patient: Patient) -> None:
    if patient.no_id_basis != NoIdBasis.CHILD_WITH_GUARDIAN.value:
        return
    actives = _active_guardians(db, patient.id)
    if not actives:
        return
    primary = next((g for g in actives if g.is_primary), actives[0])
    patient.dedupe_key = compute_dedupe_key(primary.phone, patient.full_name, patient.date_of_birth)


def add_guardian(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    payload: GuardianCreateRequest,
) -> GuardianOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    clean_name = payload.name.strip()
    if not clean_name:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_GUARDIAN", "Guardian name is required")
    norm_phone = normalize_phone(payload.phone)
    rel = _resolve_ref_value(
        db, RefListKey.GUARDIAN_RELATIONSHIP.value, payload.relationship_value, field_label="guardian relationship"
    )

    actives = _active_guardians(db, patient.id)
    make_primary = bool(payload.is_primary) or len(actives) == 0
    if make_primary:
        for existing_g in actives:
            existing_g.is_primary = False
            existing_g.updated_by_staff_id = ctx.staff_id

    guardian = PatientGuardian(
        patient_id=patient.id,
        name=clean_name,
        phone=norm_phone,
        relationship_value=rel,
        is_primary=make_primary,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(guardian)
    db.flush()

    _sync_child_dedupe_key(db, patient)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_REGISTERED",
            "Updating primary guardian collides with an existing registered child",
        ) from exc

    out = _guardian_out(guardian)
    write_audit(
        db,
        ctx,
        action="patient_guardian.create",
        entity_type="patient_guardian",
        entity_id=guardian.id,
        after=out.model_dump(),
        patient_id=patient.id,
    )
    db.commit()
    return out


def update_guardian(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    guardian_id: int,
    payload: GuardianUpdateRequest,
) -> GuardianOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    guardian = db.get(PatientGuardian, guardian_id)
    if guardian is None or guardian.patient_id != patient.id:
        raise AppError(status.HTTP_404_NOT_FOUND, "GUARDIAN_NOT_FOUND", "Guardian not found")

    if not guardian.is_active:
        raise AppError(status.HTTP_409_CONFLICT, "GUARDIAN_INACTIVE", "Deactivated guardian cannot be edited")

    before = _guardian_out(guardian).model_dump()
    fields_set = payload.model_fields_set

    if "name" in fields_set and payload.name is not None:
        clean_name = payload.name.strip()
        if not clean_name:
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_GUARDIAN", "Guardian name is required")
        guardian.name = clean_name
    if "phone" in fields_set and payload.phone is not None:
        guardian.phone = normalize_phone(payload.phone)
    if "relationship_value" in fields_set and payload.relationship_value is not None:
        guardian.relationship_value = _resolve_ref_value(
            db, RefListKey.GUARDIAN_RELATIONSHIP.value, payload.relationship_value, field_label="guardian relationship"
        )
    if "is_primary" in fields_set and payload.is_primary is not None:
        actives = _active_guardians(db, patient.id)
        if payload.is_primary:
            for other in actives:
                if other.id != guardian.id:
                    other.is_primary = False
                    other.updated_by_staff_id = ctx.staff_id
            guardian.is_primary = True
        else:
            other_primaries = [g for g in actives if g.id != guardian.id and g.is_primary]
            if not other_primaries:
                other_actives = [g for g in actives if g.id != guardian.id]
                if not other_actives:
                    raise AppError(
                        status.HTTP_422_UNPROCESSABLE_CONTENT,
                        "PRIMARY_GUARDIAN_REQUIRED",
                        "At least one active guardian must remain primary",
                    )
                other_actives[0].is_primary = True
                other_actives[0].updated_by_staff_id = ctx.staff_id
            guardian.is_primary = False

    guardian.updated_by_staff_id = ctx.staff_id
    db.flush()
    _sync_child_dedupe_key(db, patient)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_REGISTERED",
            "Guardian update collides with an existing registered child",
        ) from exc

    after = _guardian_out(guardian)
    write_audit(
        db,
        ctx,
        action="patient_guardian.update",
        entity_type="patient_guardian",
        entity_id=guardian.id,
        before=before,
        after=after.model_dump(),
        patient_id=patient.id,
    )
    db.commit()
    return after


def deactivate_guardian(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    guardian_id: int,
    reason: str | None = None,
) -> GuardianOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    guardian = db.get(PatientGuardian, guardian_id)
    if guardian is None or guardian.patient_id != patient.id:
        raise AppError(status.HTTP_404_NOT_FOUND, "GUARDIAN_NOT_FOUND", "Guardian not found")

    if not guardian.is_active:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_INACTIVE", "Guardian is already deactivated")

    remaining = list(
        db.scalars(
            select(PatientGuardian)
            .where(
                PatientGuardian.patient_id == patient.id,
                PatientGuardian.is_active.is_(True),
                PatientGuardian.id != guardian.id,
            )
            .order_by(PatientGuardian.id.asc())
        ).all()
    )
    is_minor = calculate_age(patient.date_of_birth, branch_today(ctx.branch_timezone)) < 18
    if is_minor and not remaining:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "LAST_GUARDIAN_REQUIRED",
            "Patients under 18 must keep at least one active guardian",
        )

    before = _guardian_out(guardian).model_dump()
    was_primary = guardian.is_primary
    now = utc_now()
    guardian.is_active = False
    guardian.is_primary = False
    guardian.deactivated_at = now
    guardian.deactivated_by_staff_id = ctx.staff_id
    guardian.updated_by_staff_id = ctx.staff_id

    reassigned_target: PatientGuardian | None = None
    reassigned_before: dict[str, Any] | None = None
    if was_primary and remaining:
        reassigned_target = remaining[0]
        reassigned_before = _guardian_out(reassigned_target).model_dump()
        reassigned_target.is_primary = True
        reassigned_target.updated_by_staff_id = ctx.staff_id

    if patient.no_id_basis == NoIdBasis.CHILD_WITH_GUARDIAN.value and remaining:
        primary = next((g for g in remaining if g.is_primary), remaining[0])
        patient.dedupe_key = compute_dedupe_key(primary.phone, patient.full_name, patient.date_of_birth)

    db.flush()
    after = _guardian_out(guardian)
    write_audit(
        db,
        ctx,
        action="patient_guardian.deactivate",
        entity_type="patient_guardian",
        entity_id=guardian.id,
        before=before,
        after=after.model_dump(),
        patient_id=patient.id,
        reason=reason.strip() if reason else None,
    )
    if reassigned_target is not None and reassigned_before is not None:
        write_audit(
            db,
            ctx,
            action="patient_guardian.primary_reassigned",
            entity_type="patient_guardian",
            entity_id=reassigned_target.id,
            before=reassigned_before,
            after=_guardian_out(reassigned_target).model_dump(),
            patient_id=patient.id,
            reason="Primary guardian reassigned after deactivation",
        )
    db.commit()
    return after


def add_allergy(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    payload: AllergyInput,
) -> AllergyOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    sub = payload.substance.strip()
    if not sub:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_ALLERGY", "Allergy substance is required")
    allergy = PatientAllergy(
        patient_id=patient.id,
        substance=sub,
        reaction=payload.reaction.strip() if payload.reaction else None,
        severity=payload.severity.value,
        recorded_by_staff_id=ctx.staff_id,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(allergy)
    db.flush()
    out = _allergy_out(allergy)
    write_audit(
        db,
        ctx,
        action="patient_allergy.create",
        entity_type="patient_allergy",
        entity_id=allergy.id,
        after=out.model_dump(),
        patient_id=patient.id,
    )
    db.commit()
    return out


def update_allergy(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    allergy_id: int,
    payload: AllergyUpdateRequest,
) -> AllergyOut:
    patient = get_patient_in_scope(db, ctx, patient_id)
    allergy = db.get(PatientAllergy, allergy_id)
    if allergy is None or allergy.patient_id != patient.id:
        raise AppError(status.HTTP_404_NOT_FOUND, "ALLERGY_NOT_FOUND", "Allergy record not found")

    before = _allergy_out(allergy).model_dump()
    fields_set = payload.model_fields_set
    if "substance" in fields_set and payload.substance is not None:
        sub = payload.substance.strip()
        if not sub:
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_ALLERGY", "Allergy substance is required")
        allergy.substance = sub
    if "reaction" in fields_set:
        allergy.reaction = payload.reaction.strip() if payload.reaction else None
    if "severity" in fields_set and payload.severity is not None:
        allergy.severity = payload.severity.value
    if "is_active" in fields_set and payload.is_active is not None:
        allergy.is_active = bool(payload.is_active)

    allergy.updated_by_staff_id = ctx.staff_id
    db.flush()
    after = _allergy_out(allergy)
    write_audit(
        db,
        ctx,
        action="patient_allergy.update",
        entity_type="patient_allergy",
        entity_id=allergy.id,
        before=before,
        after=after.model_dump(),
        patient_id=patient.id,
    )
    db.commit()
    return after


def change_patient_status(
    db: Session,
    ctx: CurrentUser,
    patient_id: int,
    *,
    activate: bool,
    reason: str,
) -> PatientDetailOut:
    clean_reason = reason.strip()
    if len(clean_reason) < 3:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REASON_REQUIRED",
            "Reason is required (at least 3 characters)",
        )
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")

    target_status = PatientStatus.ACTIVE.value if activate else PatientStatus.INACTIVE.value
    if patient.status == target_status:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALREADY_IN_STATUS",
            f"Patient is already {target_status}",
        )

    before = _patient_snapshot(patient)
    patient.status = target_status
    patient.deactivated_reason = None if activate else clean_reason
    patient.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="patient.reactivate" if activate else "patient.deactivate",
        entity_type="patient",
        entity_id=patient.id,
        before=before,
        after=_patient_snapshot(patient),
        patient_id=patient.id,
        reason=clean_reason,
    )
    db.commit()
    return build_patient_detail(db, patient, branch_timezone=ctx.branch_timezone)
