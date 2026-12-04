"""Follow-ups due listing, manual call reminders, unreachable, and due-date move services."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.validation import FieldValidationError, escape_like, validate_search_query
from app.models.care_plan import Followup, FollowupReminder
from app.models.clinical import Episode
from app.models.enums import FollowupReminderChannel, FollowupStatus
from app.models.foundation import Staff
from app.models.patients import Patient
from app.schemas.calendar import (
    FollowupMoveDueDateRequest,
    FollowupOut,
    FollowupPageOut,
    FollowupReminderCreateRequest,
    FollowupReminderOut,
    FollowupUnreachableRequest,
)
from app.services.availability import branch_today_local
from app.services.patient_service import mask_phone


def _load_followup_with_scope(
    db: Session, ctx: CurrentUser, followup_id: int
) -> tuple[Followup, Episode, Patient]:
    fu = db.get(Followup, followup_id)
    if fu is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "FOLLOWUP_NOT_FOUND", "Follow-up not found.")
    ep = db.get(Episode, fu.episode_id)
    if ep is None or ep.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "FOLLOWUP_NOT_FOUND", "Follow-up not found.")
    pt = db.scalar(
        select(Patient).where(
            Patient.id == ep.patient_id,
            visible_patient_filter(ctx),
        )
    )
    if pt is None:
        raise AppError(status.HTTP_403_FORBIDDEN, "OUT_OF_SCOPE", "Patient is outside your scope.")
    return fu, ep, pt


def _followup_snapshot(fu: Followup) -> dict[str, Any]:
    return {
        "id": fu.id,
        "episode_id": fu.episode_id,
        "check_label": fu.check_label,
        "due_on": fu.due_on.isoformat(),
        "status": fu.status,
        "appointment_id": fu.appointment_id,
        "outcome_notes": fu.outcome_notes,
    }


def _build_followup_out(
    db: Session,
    fu: Followup,
    ep: Episode,
    pt: Patient,
    *,
    local_today: date,
) -> FollowupOut:
    stats = db.execute(
        select(
            func.count(FollowupReminder.id),
            func.max(FollowupReminder.at),
        ).where(FollowupReminder.followup_id == fu.id)
    ).one()
    rem_count = int(stats[0] or 0)
    last_at: datetime | None = ensure_utc(stats[1]) if stats[1] is not None else None
    is_overdue = (
        fu.due_on < local_today
        and fu.status in (FollowupStatus.DUE.value, FollowupStatus.RESCHEDULED.value)
    )
    return FollowupOut(
        id=fu.id,
        patient_id=pt.id,
        patient_code=pt.code,
        patient_name=pt.full_name,
        patient_masked_phone=mask_phone(pt.phone),
        episode_id=ep.id,
        episode_code=ep.code,
        check_label=fu.check_label,
        due_on=fu.due_on,
        status=FollowupStatus(fu.status),
        appointment_id=fu.appointment_id,
        overdue=is_overdue,
        reminder_count=rem_count,
        last_reminder_at=last_at,
        outcome_notes=fu.outcome_notes,
    )


def list_followups(
    db: Session,
    ctx: CurrentUser,
    *,
    status_filter: FollowupStatus | None = None,
    overdue_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> FollowupPageOut:
    local_today = branch_today_local(ctx.branch_timezone)
    base_stmt = (
        select(Followup, Episode, Patient)
        .join(Episode, Episode.id == Followup.episode_id)
        .join(Patient, Patient.id == Episode.patient_id)
        .where(
            Episode.branch_id == ctx.branch_id,
            visible_patient_filter(ctx),
        )
    )
    count_stmt = (
        select(func.count(Followup.id))
        .join(Episode, Episode.id == Followup.episode_id)
        .join(Patient, Patient.id == Episode.patient_id)
        .where(
            Episode.branch_id == ctx.branch_id,
            visible_patient_filter(ctx),
        )
    )

    conds = []
    if status_filter is not None:
        conds.append(Followup.status == status_filter.value)
    if overdue_only:
        conds.append(
            and_(
                Followup.due_on < local_today,
                Followup.status.in_((FollowupStatus.DUE.value, FollowupStatus.RESCHEDULED.value)),
            )
        )
    if date_from is not None:
        conds.append(Followup.due_on >= date_from)
    if date_to is not None:
        conds.append(Followup.due_on <= date_to)

    clean_q = validate_search_query(q)
    if clean_q:
        pat = f"%{escape_like(clean_q)}%"
        conds.append(
            or_(
                Patient.full_name.ilike(pat, escape="\\"),
                Patient.code.ilike(pat, escape="\\"),
            )
        )

    for cond in conds:
        base_stmt = base_stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.execute(
        base_stmt.order_by(Followup.due_on.asc(), Followup.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        _build_followup_out(db, fu, ep, pt, local_today=local_today)
        for fu, ep, pt in rows
    ]
    return FollowupPageOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


def record_followup_reminder(
    db: Session,
    ctx: CurrentUser,
    followup_id: int,
    payload: FollowupReminderCreateRequest,
) -> FollowupReminderOut:
    fu, ep, pt = _load_followup_with_scope(db, ctx, followup_id)
    now = utc_now()
    rem = FollowupReminder(
        followup_id=fu.id,
        at=now,
        by_staff_id=ctx.staff_id,
        channel=FollowupReminderChannel.MANUAL.value,
        note=payload.note,
        created_by_staff_id=ctx.staff_id,
    )
    db.add(rem)
    db.flush()

    write_audit(
        db,
        ctx,
        action="followup.reminder",
        entity_type="followup",
        entity_id=fu.id,
        before=None,
        after={
            "reminder_id": rem.id,
            "channel": rem.channel,
            "note": rem.note,
            "at": ensure_utc(rem.at).isoformat(),
        },
        patient_id=pt.id,
        episode_id=ep.id,
    )
    db.commit()
    staff = db.get(Staff, ctx.staff_id)
    return FollowupReminderOut(
        id=rem.id,
        followup_id=rem.followup_id,
        at=ensure_utc(rem.at),
        by_staff_id=rem.by_staff_id,
        by_staff_name=staff.full_name if staff else ctx.full_name,
        channel=rem.channel,
        note=rem.note,
    )


def mark_followup_unreachable(
    db: Session,
    ctx: CurrentUser,
    followup_id: int,
    payload: FollowupUnreachableRequest,
) -> FollowupOut:
    fu, ep, pt = _load_followup_with_scope(db, ctx, followup_id)
    if fu.status in (FollowupStatus.DONE.value, FollowupStatus.CANCELLED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Completed or cancelled follow-ups cannot be marked unreachable.")

    before = _followup_snapshot(fu)
    fu.status = FollowupStatus.UNREACHABLE.value
    fu.outcome_notes = payload.reason
    fu.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="followup.unreachable",
        entity_type="followup",
        entity_id=fu.id,
        before=before,
        after=_followup_snapshot(fu),
        patient_id=pt.id,
        episode_id=ep.id,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(fu)
    return _build_followup_out(db, fu, ep, pt, local_today=branch_today_local(ctx.branch_timezone))


def move_followup_due_date(
    db: Session,
    ctx: CurrentUser,
    followup_id: int,
    payload: FollowupMoveDueDateRequest,
) -> FollowupOut:
    fu, ep, pt = _load_followup_with_scope(db, ctx, followup_id)
    if fu.status in (FollowupStatus.DONE.value, FollowupStatus.CANCELLED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Completed or cancelled follow-ups cannot be moved.")

    local_today = branch_today_local(ctx.branch_timezone)
    if payload.due_on < local_today:
        raise FieldValidationError({"due_on": "New follow-up due date cannot be in the past."})

    before = _followup_snapshot(fu)
    fu.due_on = payload.due_on
    fu.status = FollowupStatus.RESCHEDULED.value
    fu.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="followup.move_due_date",
        entity_type="followup",
        entity_id=fu.id,
        before=before,
        after=_followup_snapshot(fu),
        patient_id=pt.id,
        episode_id=ep.id,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(fu)
    return _build_followup_out(db, fu, ep, pt, local_today=local_today)
