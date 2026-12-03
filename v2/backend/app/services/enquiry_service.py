"""Enquiry CRUD, follow-ups, lost status, and patient conversion service."""
from __future__ import annotations

import re
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.validation import (
    FieldValidationError,
    escape_like,
    validate_reason,
    validate_search_query,
)
from app.db.codes import CODE_PREFIXES, next_code
from app.models.enums import EnquiryStatus, RefListKey
from app.models.foundation import Staff
from app.models.patients import Enquiry, EnquiryFollowup, Patient
from app.schemas.enquiries import (
    EnquiryCreateRequest,
    EnquiryDetailOut,
    EnquiryFollowupOut,
    EnquiryListItemOut,
    EnquiryPageOut,
    EnquiryUpdateRequest,
)
from app.services.patient_service import _resolve_ref_value, normalize_phone


def _get_branch_enquiry(db: Session, ctx: CurrentUser, enquiry_id: int) -> Enquiry:
    enq = db.get(Enquiry, enquiry_id)
    if enq is None or enq.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "ENQUIRY_NOT_FOUND", "Enquiry not found")
    return enq


def _enquiry_snapshot(enq: Enquiry) -> dict[str, Any]:
    return {
        "code": enq.code,
        "branch_id": enq.branch_id,
        "name": enq.name,
        "phone": enq.phone,
        "source_value": enq.source_value,
        "need": enq.need,
        "status": enq.status,
        "lost_reason": enq.lost_reason,
        "converted_patient_id": enq.converted_patient_id,
    }


def _build_enquiry_detail(db: Session, enq: Enquiry) -> EnquiryDetailOut:
    fu_rows = db.execute(
        select(EnquiryFollowup, Staff.full_name)
        .outerjoin(Staff, Staff.id == EnquiryFollowup.by_staff_id)
        .where(EnquiryFollowup.enquiry_id == enq.id)
        .order_by(EnquiryFollowup.at.desc(), EnquiryFollowup.id.desc())
    ).all()
    followups = [
        EnquiryFollowupOut(
            id=fu.id,
            enquiry_id=fu.enquiry_id,
            at=fu.at,
            note=fu.note,
            by_staff_id=fu.by_staff_id,
            by_staff_name=staff_name,
        )
        for fu, staff_name in fu_rows
    ]
    pt_code = None
    if enq.converted_patient_id is not None:
        pt = db.get(Patient, enq.converted_patient_id)
        pt_code = pt.code if pt else None

    latest = followups[0] if followups else None
    return EnquiryDetailOut(
        id=enq.id,
        code=enq.code,
        branch_id=enq.branch_id,
        name=enq.name,
        phone=enq.phone,
        source_value=enq.source_value,
        need=enq.need,
        status=EnquiryStatus(enq.status),
        lost_reason=enq.lost_reason,
        converted_patient_id=enq.converted_patient_id,
        converted_patient_code=pt_code,
        enquired_at=enq.enquired_at,
        last_followup_at=latest.at if latest else None,
        last_followup_note=latest.note if latest else None,
        followup_count=len(followups),
        followups=followups,
    )


def list_enquiries(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    status_filter: EnquiryStatus | None = None,
    page: int = 1,
    page_size: int = 25,
) -> EnquiryPageOut:
    filters: list[Any] = [Enquiry.branch_id == ctx.branch_id]
    if status_filter is not None:
        filters.append(Enquiry.status == status_filter.value)
    clean_q = validate_search_query(q)
    if clean_q:
        esc = escape_like(clean_q)
        pattern = f"%{esc}%"
        terms = [
            Enquiry.name.ilike(pattern, escape="\\"),
            Enquiry.code.ilike(pattern, escape="\\"),
        ]
        digits = re.sub(r"\D+", "", clean_q)
        if digits:
            terms.append(Enquiry.phone.ilike(f"%{digits}%", escape="\\"))
        filters.append(or_(*terms))

    total = int(db.scalar(select(func.count(Enquiry.id)).where(*filters)) or 0)
    rows = db.scalars(
        select(Enquiry)
        .where(*filters)
        .order_by(Enquiry.enquired_at.desc(), Enquiry.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    enq_ids = [e.id for e in rows]
    fu_stats: dict[int, list[EnquiryFollowup]] = {eid: [] for eid in enq_ids}
    if enq_ids:
        all_fus = db.scalars(
            select(EnquiryFollowup)
            .where(EnquiryFollowup.enquiry_id.in_(enq_ids))
            .order_by(EnquiryFollowup.at.desc(), EnquiryFollowup.id.desc())
        ).all()
        for fu in all_fus:
            fu_stats[fu.enquiry_id].append(fu)

    pt_ids = [e.converted_patient_id for e in rows if e.converted_patient_id is not None]
    pt_codes: dict[int, str] = {}
    if pt_ids:
        for pid, pcode in db.execute(select(Patient.id, Patient.code).where(Patient.id.in_(pt_ids))).all():
            pt_codes[pid] = pcode

    items: list[EnquiryListItemOut] = []
    for enq in rows:
        fus = fu_stats.get(enq.id, [])
        latest = fus[0] if fus else None
        items.append(
            EnquiryListItemOut(
                id=enq.id,
                code=enq.code,
                branch_id=enq.branch_id,
                name=enq.name,
                phone=enq.phone,
                source_value=enq.source_value,
                need=enq.need,
                status=EnquiryStatus(enq.status),
                lost_reason=enq.lost_reason,
                converted_patient_id=enq.converted_patient_id,
                converted_patient_code=pt_codes.get(enq.converted_patient_id) if enq.converted_patient_id else None,
                enquired_at=enq.enquired_at,
                last_followup_at=latest.at if latest else None,
                last_followup_note=latest.note if latest else None,
                followup_count=len(fus),
            )
        )
    return EnquiryPageOut(items=items, total=total, page=page, page_size=page_size)


def get_enquiry_detail(db: Session, ctx: CurrentUser, enquiry_id: int) -> EnquiryDetailOut:
    enq = _get_branch_enquiry(db, ctx, enquiry_id)
    return _build_enquiry_detail(db, enq)


def create_enquiry(
    db: Session,
    ctx: CurrentUser,
    payload: EnquiryCreateRequest,
) -> EnquiryDetailOut:
    clean_name = " ".join(payload.name.strip().split())
    if not clean_name:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_NAME", "Enquiry name is required")
    norm_phone = normalize_phone(payload.phone)
    source_val: str | None = None
    if payload.source_value and payload.source_value.strip():
        source_val = _resolve_ref_value(
            db, RefListKey.REFERRAL_SOURCE.value, payload.source_value, field_label="referral source"
        )

    enq = Enquiry(
        code=next_code(db, CODE_PREFIXES["enquiry"]),
        branch_id=ctx.branch_id,
        name=clean_name,
        phone=norm_phone,
        source_value=source_val,
        need=payload.need.strip() if payload.need and payload.need.strip() else None,
        status=EnquiryStatus.OPEN.value,
        enquired_at=utc_now(),
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(enq)
    db.flush()
    write_audit(
        db,
        ctx,
        action="enquiry.create",
        entity_type="enquiry",
        entity_id=enq.id,
        after=_enquiry_snapshot(enq),
    )
    db.commit()
    return _build_enquiry_detail(db, enq)


def update_enquiry(
    db: Session,
    ctx: CurrentUser,
    enquiry_id: int,
    payload: EnquiryUpdateRequest,
) -> EnquiryDetailOut:
    enq = _get_branch_enquiry(db, ctx, enquiry_id)
    if enq.status == EnquiryStatus.CONVERTED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ENQUIRY_ALREADY_CONVERTED",
            "Converted enquiries cannot be edited",
        )
    before = _enquiry_snapshot(enq)
    fields_set = payload.model_fields_set
    if "name" in fields_set and payload.name is not None:
        clean_name = " ".join(payload.name.strip().split())
        if not clean_name:
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_NAME", "Enquiry name is required")
        enq.name = clean_name
    if "phone" in fields_set and payload.phone is not None:
        enq.phone = normalize_phone(payload.phone)
    if "source_value" in fields_set:
        if payload.source_value and payload.source_value.strip():
            enq.source_value = _resolve_ref_value(
                db, RefListKey.REFERRAL_SOURCE.value, payload.source_value, field_label="referral source"
            )
        else:
            enq.source_value = None
    if "need" in fields_set:
        enq.need = payload.need.strip() if payload.need and payload.need.strip() else None

    enq.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(
        db,
        ctx,
        action="enquiry.update",
        entity_type="enquiry",
        entity_id=enq.id,
        before=before,
        after=_enquiry_snapshot(enq),
    )
    db.commit()
    return _build_enquiry_detail(db, enq)


def add_followup(
    db: Session,
    ctx: CurrentUser,
    enquiry_id: int,
    note: str,
) -> EnquiryDetailOut:
    clean_note = note.strip()
    if not clean_note:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "NOTE_REQUIRED", "Follow-up note is required")

    enq = _get_branch_enquiry(db, ctx, enquiry_id)
    if enq.status in {EnquiryStatus.CONVERTED.value, EnquiryStatus.LOST.value}:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ENQUIRY_CLOSED",
            f"Cannot add follow-up to a {enq.status} enquiry",
        )

    before_status = enq.status
    fu = EnquiryFollowup(
        enquiry_id=enq.id,
        at=utc_now(),
        note=clean_note,
        by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
    )
    db.add(fu)
    if enq.status == EnquiryStatus.OPEN.value:
        enq.status = EnquiryStatus.FOLLOW_UP.value
    enq.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="enquiry.followup",
        entity_type="enquiry",
        entity_id=enq.id,
        before={"status": before_status},
        after={"status": enq.status, "followup_id": fu.id, "note": clean_note},
    )
    db.commit()
    return _build_enquiry_detail(db, enq)


def mark_enquiry_lost(
    db: Session,
    ctx: CurrentUser,
    enquiry_id: int,
    reason: str,
) -> EnquiryDetailOut:
    try:
        clean_reason = validate_reason(reason, min_length=3, max_length=2000, required=True)
    except ValueError as exc:
        raise FieldValidationError({"reason": str(exc)}) from exc
    assert clean_reason is not None
    enq = _get_branch_enquiry(db, ctx, enquiry_id)
    if enq.status == EnquiryStatus.CONVERTED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ENQUIRY_ALREADY_CONVERTED",
            "Converted enquiries cannot be marked lost",
        )
    if enq.status == EnquiryStatus.LOST.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_LOST", "Enquiry is already marked lost")

    before = _enquiry_snapshot(enq)
    enq.status = EnquiryStatus.LOST.value
    enq.lost_reason = clean_reason
    enq.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="enquiry.lost",
        entity_type="enquiry",
        entity_id=enq.id,
        before=before,
        after=_enquiry_snapshot(enq),
        reason=clean_reason,
    )
    db.commit()
    return _build_enquiry_detail(db, enq)


def convert_enquiry(
    db: Session,
    ctx: CurrentUser,
    enquiry_id: int,
    patient_id: int,
) -> EnquiryDetailOut:
    enq = _get_branch_enquiry(db, ctx, enquiry_id)
    if enq.status == EnquiryStatus.CONVERTED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ENQUIRY_ALREADY_CONVERTED",
            "Enquiry is already converted to a patient",
        )
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Target patient not found")

    before = _enquiry_snapshot(enq)
    enq.status = EnquiryStatus.CONVERTED.value
    enq.converted_patient_id = patient.id
    enq.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="enquiry.convert",
        entity_type="enquiry",
        entity_id=enq.id,
        before=before,
        after=_enquiry_snapshot(enq),
        patient_id=patient.id,
    )
    db.commit()
    return _build_enquiry_detail(db, enq)
