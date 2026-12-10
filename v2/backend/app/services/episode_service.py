"""Check-in episode lifecycle, episode clinician reassign, and patient episodes services."""
from __future__ import annotations

from datetime import time, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError
from app.db.codes import CODE_PREFIXES, next_code
from app.models.care_plan import Followup
from app.models.clinical import Appointment, Episode, EpisodeClinician, EpisodeEvent
from app.models.enums import (
    AppointmentKind,
    AppointmentStatus,
    EpisodeClinicianRole,
    EpisodeEventType,
    EpisodeStatus,
    StaffStatus,
)
from app.models.foundation import Staff
from app.models.patients import Patient
from app.schemas.calendar import (
    AppointmentCheckInRequest,
    AppointmentOut,
    CheckInResponseOut,
    EpisodeClinicianOut,
    EpisodeOut,
    ReassignClinicianRequest,
    ReassignClinicianResponseOut,
    ReassignPreviewOut,
    UnmovedAppointmentOut,
)
from app.services.availability import (
    branch_today_local,
    is_staff_bookable,
    is_staff_permitted_for_role,
    local_to_utc,
    utc_to_local,
)
from app.services.calendar_service import (
    acquire_staff_lock,
    appointment_snapshot,
    appointment_to_out,
    validate_slot_and_overlaps,
)


def episode_to_out(db: Session, ep: Episode, *, ctx: CurrentUser | None = None) -> EpisodeOut:
    clin_rows = db.execute(
        select(EpisodeClinician, Staff)
        .join(Staff, Staff.id == EpisodeClinician.staff_id)
        .where(EpisodeClinician.episode_id == ep.id)
        .order_by(EpisodeClinician.to_at.is_not(None).asc(), EpisodeClinician.id.asc())
    ).all()
    clinicians = [
        EpisodeClinicianOut(
            id=ec.id,
            staff_id=ec.staff_id,
            staff_name=st.full_name,
            staff_code=st.code,
            role=EpisodeClinicianRole(ec.role),
            from_at=ensure_utc(ec.from_at),
            to_at=ensure_utc(ec.to_at) if ec.to_at else None,
        )
        for ec, st in clin_rows
        if ec.to_at is None
    ]
    upcoming_booked: list[AppointmentOut] = []
    if ctx is not None:
        active_staff_ids = {c.staff_id for c in clinicians}
        if active_staff_ids:
            now_dt = utc_now()
            appts = db.scalars(
                select(Appointment)
                .where(
                    Appointment.patient_id == ep.patient_id,
                    Appointment.branch_id == ep.branch_id,
                    Appointment.staff_id.in_(active_staff_ids),
                    Appointment.status == AppointmentStatus.BOOKED.value,
                    Appointment.starts_at > now_dt,
                )
                .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
            ).all()
            upcoming_booked = [appointment_to_out(db, ctx, a, force_visible=True) for a in appts]
    return EpisodeOut(
        id=ep.id,
        code=ep.code,
        branch_id=ep.branch_id,
        patient_id=ep.patient_id,
        episode_no=ep.episode_no,
        title=ep.title,
        status=EpisodeStatus(ep.status),
        opened_at=ensure_utc(ep.opened_at),
        closed_at=ensure_utc(ep.closed_at) if ep.closed_at else None,
        close_reason=ep.close_reason,
        clinicians=clinicians,
        upcoming_booked_appointments=upcoming_booked,
    )


def _episode_snapshot(ep: Episode) -> dict[str, Any]:
    return {
        "id": ep.id,
        "code": ep.code,
        "patient_id": ep.patient_id,
        "episode_no": ep.episode_no,
        "title": ep.title,
        "status": ep.status,
        "opened_at": ensure_utc(ep.opened_at).isoformat(),
        "closed_at": ensure_utc(ep.closed_at).isoformat() if ep.closed_at else None,
        "close_reason": ep.close_reason,
    }


def _ensure_active_episode_clinician(
    db: Session,
    *,
    ctx: CurrentUser,
    episode_id: int,
    staff_id: int,
    role: EpisodeClinicianRole,
    now_dt,
    match_staff_id: bool = True,
) -> EpisodeClinician | None:
    """Ensure an active episode_clinician row exists; returns newly created row or None."""
    filters = [
        EpisodeClinician.episode_id == episode_id,
        EpisodeClinician.role == role.value,
        EpisodeClinician.to_at.is_(None),
    ]
    if match_staff_id:
        filters.append(EpisodeClinician.staff_id == staff_id)
    existing = db.scalar(select(EpisodeClinician).where(*filters))
    if existing is not None:
        return None
    ec = EpisodeClinician(
        episode_id=episode_id,
        staff_id=staff_id,
        role=role.value,
        from_at=now_dt,
        to_at=None,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(ec)
    return ec


def check_in_appointment(
    db: Session,
    ctx: CurrentUser,
    appointment_id: int,
    payload: AppointmentCheckInRequest,
) -> CheckInResponseOut:
    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found.")

    if appt.status != AppointmentStatus.BOOKED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVALID_STATUS",
            f"Cannot check in an appointment with status '{appt.status}'. Only booked appointments can be checked in.",
        )

    local_today = branch_today_local(ctx.branch_timezone)
    appt_local_date = utc_to_local(appt.starts_at, ctx.branch_timezone).date()
    if appt_local_date != local_today:
        raise AppError(status.HTTP_409_CONFLICT, "WRONG_CHECKIN_DATE", "Check-in is only allowed on the appointment's scheduled date.")

    now = utc_now()
    before = appointment_snapshot(appt)
    target_episode: Episode | None = None
    episode_action = "none"
    created_clinicians: list[EpisodeClinician] = []

    if appt.kind in (AppointmentKind.ASSESSMENT.value, AppointmentKind.RECONSULTATION.value):
        episodes = db.scalars(
            select(Episode)
            .where(Episode.patient_id == appt.patient_id)
            .order_by(Episode.episode_no.desc())
        ).all()

        if not episodes:
            ep = Episode(
                code=next_code(db, CODE_PREFIXES["episode"]),
                branch_id=ctx.branch_id,
                patient_id=appt.patient_id,
                episode_no=1,
                title=f"Episode 1 ({appt.kind})",
                status=EpisodeStatus.OPEN.value,
                opened_at=now,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
            db.add(ep)
            db.flush()
            db.add(
                EpisodeEvent(
                    episode_id=ep.id,
                    event=EpisodeEventType.OPENED.value,
                    at=now,
                    by_staff_id=ctx.staff_id,
                    created_by_staff_id=ctx.staff_id,
                )
            )
            target_episode = ep
            episode_action = "created_first"
        else:
            open_ep = next((e for e in episodes if e.status == EpisodeStatus.OPEN.value), None)
            latest_closed = next((e for e in episodes if e.status == EpisodeStatus.CLOSED.value), None)
            window_days = int(get_setting(db, ctx.branch_id, "episode_window_days"))

            reopen_eligible = False
            if window_days > 0 and latest_closed is not None and latest_closed.closed_at is not None:
                close_date = utc_to_local(latest_closed.closed_at, ctx.branch_timezone).date()
                if (local_today - close_date).days <= window_days:
                    reopen_eligible = True

            if payload.episode_choice is None:
                suggested = "continue_open" if open_ep is not None else ("reopen" if reopen_eligible else "new")
                options: list[dict[str, Any]] = []
                if open_ep is not None:
                    options.append(
                        {
                            "choice": "continue_open",
                            "episode_id": open_ep.id,
                            "episode_code": open_ep.code,
                            "episode_no": open_ep.episode_no,
                            "title": open_ep.title,
                            "opened_at": utc_to_local(open_ep.opened_at, ctx.branch_timezone).date().isoformat(),
                            "closed_at": None,
                            "label": f"Continue current problem ({open_ep.code}, opened {utc_to_local(open_ep.opened_at, ctx.branch_timezone).date().isoformat()})",
                            "suggested": suggested == "continue_open",
                        }
                    )
                if reopen_eligible and latest_closed is not None:
                    assert latest_closed.closed_at is not None
                    closed_dt_str = utc_to_local(latest_closed.closed_at, ctx.branch_timezone).date().isoformat()
                    options.append(
                        {
                            "choice": "reopen",
                            "episode_id": latest_closed.id,
                            "episode_code": latest_closed.code,
                            "episode_no": latest_closed.episode_no,
                            "title": latest_closed.title,
                            "opened_at": utc_to_local(latest_closed.opened_at, ctx.branch_timezone).date().isoformat(),
                            "closed_at": closed_dt_str,
                            "label": f"Reopen previous problem ({latest_closed.code}, closed {closed_dt_str})",
                            "suggested": suggested == "reopen",
                        }
                    )
                next_no = episodes[0].episode_no + 1
                options.append(
                    {
                        "choice": "new",
                        "episode_id": None,
                        "episode_code": None,
                        "episode_no": next_no,
                        "title": f"Episode {next_no}",
                        "opened_at": None,
                        "closed_at": None,
                        "label": f"Start a new problem (Episode {next_no})",
                        "suggested": suggested == "new",
                    }
                )
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "EPISODE_CHOICE_REQUIRED",
                    "Patient has existing episodes. Choose how to record this visit.",
                    extra={"options": options, "suggested": suggested},
                )

            if payload.episode_choice == "continue_open":
                if open_ep is None:
                    raise AppError(status.HTTP_409_CONFLICT, "NO_OPEN_EPISODE", "Patient has no open episode to continue.")
                target_episode = open_ep
                episode_action = "continued_open"
            elif payload.episode_choice == "reopen":
                if not reopen_eligible or latest_closed is None:
                    raise AppError(
                        status.HTTP_409_CONFLICT,
                        "REOPEN_WINDOW_EXPIRED",
                        "Previous closed episode is not eligible for reopening.",
                    )
                latest_closed.status = EpisodeStatus.OPEN.value
                latest_closed.closed_at = None
                latest_closed.close_reason = None
                latest_closed.updated_by_staff_id = ctx.staff_id
                db.add(
                    EpisodeEvent(
                        episode_id=latest_closed.id,
                        event=EpisodeEventType.REOPENED.value,
                        at=now,
                        by_staff_id=ctx.staff_id,
                        reason="returned within window",
                        created_by_staff_id=ctx.staff_id,
                    )
                )
                target_episode = latest_closed
                episode_action = "reopened"
            else:
                next_no = episodes[0].episode_no + 1
                ep = Episode(
                    code=next_code(db, CODE_PREFIXES["episode"]),
                    branch_id=ctx.branch_id,
                    patient_id=appt.patient_id,
                    episode_no=next_no,
                    title=f"Episode {next_no} ({appt.kind})",
                    status=EpisodeStatus.OPEN.value,
                    opened_at=now,
                    created_by_staff_id=ctx.staff_id,
                    updated_by_staff_id=ctx.staff_id,
                )
                db.add(ep)
                db.flush()
                db.add(
                    EpisodeEvent(
                        episode_id=ep.id,
                        event=EpisodeEventType.OPENED.value,
                        at=now,
                        by_staff_id=ctx.staff_id,
                        created_by_staff_id=ctx.staff_id,
                    )
                )
                target_episode = ep
                episode_action = "created_new"

        appt.episode_id = target_episode.id
        for role, match_staff in (
            (EpisodeClinicianRole.ASSESSING_DOCTOR, True),
            (EpisodeClinicianRole.OWNER_DOCTOR, False),
        ):
            created_ec = _ensure_active_episode_clinician(
                db,
                ctx=ctx,
                episode_id=target_episode.id,
                staff_id=appt.staff_id,
                role=role,
                now_dt=now,
                match_staff_id=match_staff,
            )
            if created_ec is not None:
                created_clinicians.append(created_ec)
    elif appt.kind == AppointmentKind.FOLLOW_UP.value:
        fu = db.get(Followup, appt.followup_id) if appt.followup_id is not None else None
        if fu is None:
            raise AppError(status.HTTP_409_CONFLICT, "FOLLOWUP_MISSING", "Follow-up link missing for appointment.")
        target_episode = db.get(Episode, fu.episode_id)
        if target_episode is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "EPISODE_NOT_FOUND", "Linked episode not found.")
        appt.episode_id = target_episode.id
        episode_action = "linked_followup"

    appt.status = AppointmentStatus.ARRIVED.value
    appt.checked_in_at = now
    appt.checked_in_by_staff_id = ctx.staff_id
    appt.updated_by_staff_id = ctx.staff_id
    db.flush()

    after_snapshot = {**appointment_snapshot(appt), "episode_action": episode_action}
    if created_clinicians:
        after_snapshot["episode_clinicians_created"] = [
            {"id": ec.id, "role": ec.role, "staff_id": ec.staff_id}
            for ec in created_clinicians
        ]

    write_audit(
        db,
        ctx,
        action="appointment.check_in",
        entity_type="appointment",
        entity_id=appt.id,
        before=before,
        after=after_snapshot,
        patient_id=appt.patient_id,
        episode_id=appt.episode_id,
    )
    db.commit()
    db.refresh(appt)
    return CheckInResponseOut(
        appointment=appointment_to_out(db, ctx, appt, force_visible=True),
        episode=episode_to_out(db, target_episode) if target_episode else None,
        episode_action=episode_action,
        message="Patient checked in and is now waiting for vitals.",
    )


def list_patient_episodes(db: Session, ctx: CurrentUser, patient_id: int) -> list[EpisodeOut]:
    pt = db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            Patient.home_branch_id == ctx.branch_id,
            visible_patient_filter(ctx),
        )
    )
    if pt is None:
        raw_pt = db.get(Patient, patient_id)
        if raw_pt is None or raw_pt.home_branch_id != ctx.branch_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")
        raise AppError(status.HTTP_403_FORBIDDEN, "OUT_OF_SCOPE", "Patient is outside your scope.")

    episodes = db.scalars(
        select(Episode)
        .where(Episode.patient_id == pt.id)
        .order_by(Episode.episode_no.desc(), Episode.id.desc())
    ).all()
    return [episode_to_out(db, ep, ctx=ctx) for ep in episodes]


REASSIGNABLE_ROLES: tuple[EpisodeClinicianRole, ...] = (
    EpisodeClinicianRole.OWNER_DOCTOR,
    EpisodeClinicianRole.TREATING_THERAPIST,
)


def _ensure_reassignable_role(role: EpisodeClinicianRole) -> None:
    if role not in REASSIGNABLE_ROLES:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REASSIGN_ROLE_NOT_ALLOWED",
            "The assessing doctor records who examined the patient and cannot be reassigned. Change the responsible doctor instead.",
        )


def _ensure_episode_in_scope(db: Session, ctx: CurrentUser, episode_id: int) -> Episode:
    ep = db.get(Episode, episode_id)
    if ep is None or ep.branch_id != ctx.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "EPISODE_NOT_FOUND", "Episode not found.")
    pt_in_scope = db.scalar(
        select(Patient.id).where(
            Patient.id == ep.patient_id,
            Patient.home_branch_id == ctx.branch_id,
            visible_patient_filter(ctx),
        )
    )
    if pt_in_scope is None:
        raise AppError(status.HTTP_403_FORBIDDEN, "OUT_OF_SCOPE", "Patient is outside your scope.")
    return ep


def get_reassign_preview(
    db: Session,
    ctx: CurrentUser,
    episode_id: int,
    role: EpisodeClinicianRole,
) -> ReassignPreviewOut:
    ep = _ensure_episode_in_scope(db, ctx, episode_id)
    _ensure_reassignable_role(role)
    active_rows = db.execute(
        select(EpisodeClinician, Staff)
        .join(Staff, Staff.id == EpisodeClinician.staff_id)
        .where(
            EpisodeClinician.episode_id == ep.id,
            EpisodeClinician.role == role.value,
            EpisodeClinician.to_at.is_(None),
        )
        .order_by(EpisodeClinician.id.asc())
    ).all()

    active_staff_ids = {ec.staff_id for ec, _ in active_rows}
    current_staff = active_rows[0][1] if active_rows else None

    now_dt = utc_now()
    upcoming_booked: list[AppointmentOut] = []
    if active_staff_ids:
        appts = db.scalars(
            select(Appointment)
            .where(
                Appointment.patient_id == ep.patient_id,
                Appointment.branch_id == ctx.branch_id,
                Appointment.staff_id.in_(active_staff_ids),
                Appointment.status == AppointmentStatus.BOOKED.value,
                Appointment.starts_at > now_dt,
            )
            .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
        ).all()
        upcoming_booked = [appointment_to_out(db, ctx, a, force_visible=True) for a in appts]

    local_today = branch_today_local(ctx.branch_timezone)
    day_start_utc = local_to_utc(local_today, time.min, ctx.branch_timezone)
    day_end_utc = local_to_utc(local_today + timedelta(days=1), time.min, ctx.branch_timezone)
    arrived_filter = (
        or_(Appointment.staff_id.in_(active_staff_ids), Appointment.episode_id == ep.id)
        if active_staff_ids
        else (Appointment.episode_id == ep.id)
    )
    arrived_today_count = int(
        db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.patient_id == ep.patient_id,
                Appointment.branch_id == ctx.branch_id,
                Appointment.status == AppointmentStatus.ARRIVED.value,
                Appointment.starts_at >= day_start_utc,
                Appointment.starts_at < day_end_utc,
                arrived_filter,
            )
        )
        or 0
    )

    return ReassignPreviewOut(
        episode_id=ep.id,
        episode_code=ep.code,
        role=role,
        current_staff_id=current_staff.id if current_staff else None,
        current_staff_name=current_staff.full_name if current_staff else None,
        upcoming_booked_appointments=upcoming_booked,
        arrived_today_count=arrived_today_count,
    )


def reassign_episode_clinician(
    db: Session,
    ctx: CurrentUser,
    episode_id: int,
    payload: ReassignClinicianRequest,
) -> ReassignClinicianResponseOut:
    ep = _ensure_episode_in_scope(db, ctx, episode_id)
    _ensure_reassignable_role(payload.role)

    acquire_staff_lock(db, payload.new_staff_id)
    ep = db.get(Episode, episode_id)
    assert ep is not None

    new_staff = db.get(Staff, payload.new_staff_id)
    if new_staff is None or new_staff.status != StaffStatus.ACTIVE.value:
        db.rollback()
        raise FieldValidationError({"new_staff_id": "Selected staff member is not active."})
    if not is_staff_permitted_for_role(
        db, branch_id=ctx.branch_id, staff_id=payload.new_staff_id, role=payload.role.value
    ):
        db.rollback()
        raise FieldValidationError({"new_staff_id": f"Selected staff member is not permitted for role {payload.role.value}."})

    now = utc_now()
    active_rows = db.scalars(
        select(EpisodeClinician).where(
            EpisodeClinician.episode_id == ep.id,
            EpisodeClinician.role == payload.role.value,
            EpisodeClinician.to_at.is_(None),
        )
    ).all()
    old_staff_ids: set[int] = {row.staff_id for row in active_rows}
    if payload.new_staff_id in old_staff_ids:
        db.rollback()
        role_label = (
            "responsible doctor"
            if payload.role == EpisodeClinicianRole.OWNER_DOCTOR
            else "therapist"
        )
        raise AppError(
            status.HTTP_409_CONFLICT,
            "REASSIGN_SAME_CLINICIAN",
            f"{new_staff.full_name} already holds the {role_label} role for this episode.",
        )

    old_staff_map: dict[int, Staff] = {}
    if old_staff_ids:
        for st in db.scalars(select(Staff).where(Staff.id.in_(old_staff_ids))).all():
            old_staff_map[st.id] = st
    primary_old_staff = old_staff_map.get(active_rows[0].staff_id) if active_rows else None

    before_clinicians = []
    for row in active_rows:
        st_old = old_staff_map.get(row.staff_id)
        before_clinicians.append(
            {
                "id": row.id,
                "staff_id": row.staff_id,
                "staff_name": st_old.full_name if st_old else None,
                "role": row.role,
                "to_at": None,
            }
        )
        row.to_at = now
        row.updated_by_staff_id = ctx.staff_id

    new_row = EpisodeClinician(
        episode_id=ep.id,
        staff_id=payload.new_staff_id,
        role=payload.role.value,
        from_at=now,
        to_at=None,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(new_row)
    db.flush()

    moved_ids: list[int] = []
    kept_ids: list[int] = []
    unmoved: list[UnmovedAppointmentOut] = []

    if payload.appointments is not None:
        seen_appt_ids: set[int] = set()
        for dec in payload.appointments:
            if dec.appointment_id in seen_appt_ids:
                db.rollback()
                raise FieldValidationError({"appointments": "Duplicate appointment decision."})
            seen_appt_ids.add(dec.appointment_id)

        eligible_appts = db.scalars(
            select(Appointment)
            .where(
                Appointment.patient_id == ep.patient_id,
                Appointment.branch_id == ctx.branch_id,
                Appointment.staff_id.in_(old_staff_ids) if old_staff_ids else Appointment.id == -1,
                Appointment.status == AppointmentStatus.BOOKED.value,
                Appointment.starts_at > now,
            )
        ).all()
        eligible_by_id = {a.id: a for a in eligible_appts}

        move_targets: list[Appointment] = []
        conflicts: list[UnmovedAppointmentOut] = []
        for dec in payload.appointments:
            if dec.action != "move":
                if dec.appointment_id in eligible_by_id:
                    kept_ids.append(dec.appointment_id)
                continue
            appt = eligible_by_id.get(dec.appointment_id)
            if appt is None:
                raw_appt = db.get(Appointment, dec.appointment_id)
                if raw_appt is None or raw_appt.patient_id != ep.patient_id or raw_appt.branch_id != ctx.branch_id:
                    db.rollback()
                    raise AppError(status.HTTP_404_NOT_FOUND, "APPOINTMENT_NOT_FOUND", "Appointment not found for this patient.")
                s_loc = utc_to_local(raw_appt.starts_at, ctx.branch_timezone)
                conflicts.append(
                    UnmovedAppointmentOut(
                        appointment_id=raw_appt.id,
                        code=raw_appt.code,
                        local_date=s_loc.date().isoformat(),
                        local_start_time=s_loc.strftime("%H:%M"),
                        reason="Only upcoming booked appointments with the previous clinician can be moved.",
                    )
                )
                continue
            if appt.staff_id == payload.new_staff_id:
                continue
            s_local = utc_to_local(appt.starts_at, ctx.branch_timezone)
            try:
                if not is_staff_bookable(
                    db, branch_id=ctx.branch_id, staff_id=payload.new_staff_id, kind=appt.kind
                ):
                    raise AppError(status.HTTP_409_CONFLICT, "NOT_BOOKABLE", "New clinician is not bookable for this appointment kind.")
                validate_slot_and_overlaps(
                    db,
                    branch_id=ctx.branch_id,
                    branch_timezone=ctx.branch_timezone,
                    staff_id=payload.new_staff_id,
                    patient_id=appt.patient_id,
                    kind=appt.kind,
                    target_date=s_local.date(),
                    start_time_str=s_local.strftime("%H:%M"),
                    exclude_appt_id=appt.id,
                )
            except (AppError, FieldValidationError) as exc:
                msg = exc.message if isinstance(exc, AppError) else next(iter(exc.fields.values()))
                conflicts.append(
                    UnmovedAppointmentOut(
                        appointment_id=appt.id,
                        code=appt.code,
                        local_date=s_local.date().isoformat(),
                        local_start_time=s_local.strftime("%H:%M"),
                        reason=msg,
                    )
                )
                continue
            move_targets.append(appt)

        if conflicts:
            db.rollback()
            raise AppError(
                status.HTTP_409_CONFLICT,
                "REASSIGN_APPOINTMENT_CONFLICT",
                "One or more selected appointments cannot be moved to the new clinician.",
                extra={"conflicts": [c.model_dump() for c in conflicts]},
            )

        for appt in move_targets:
            appt_before = appointment_snapshot(appt)
            appt.staff_id = payload.new_staff_id
            appt.updated_by_staff_id = ctx.staff_id
            db.flush()
            write_audit(
                db,
                ctx,
                action="appointment.reassign_move",
                entity_type="appointment",
                entity_id=appt.id,
                before=appt_before,
                after=appointment_snapshot(appt),
                patient_id=appt.patient_id,
                episode_id=ep.id,
                reason=payload.reason,
            )
            moved_ids.append(appt.id)
    elif old_staff_ids:
        future_appts = db.scalars(
            select(Appointment)
            .where(
                Appointment.patient_id == ep.patient_id,
                Appointment.branch_id == ctx.branch_id,
                Appointment.staff_id.in_(old_staff_ids),
                Appointment.status == AppointmentStatus.BOOKED.value,
                Appointment.starts_at > now,
            )
            .order_by(Appointment.starts_at.asc(), Appointment.id.asc())
        ).all()
        if payload.move_future_appointments:
            for appt in future_appts:
                if appt.staff_id == payload.new_staff_id:
                    continue
                s_local = utc_to_local(appt.starts_at, ctx.branch_timezone)
                try:
                    if not is_staff_bookable(
                        db, branch_id=ctx.branch_id, staff_id=payload.new_staff_id, kind=appt.kind
                    ):
                        raise AppError(status.HTTP_409_CONFLICT, "NOT_BOOKABLE", "New clinician is not bookable for this appointment kind.")
                    validate_slot_and_overlaps(
                        db,
                        branch_id=ctx.branch_id,
                        branch_timezone=ctx.branch_timezone,
                        staff_id=payload.new_staff_id,
                        patient_id=appt.patient_id,
                        kind=appt.kind,
                        target_date=s_local.date(),
                        start_time_str=s_local.strftime("%H:%M"),
                        exclude_appt_id=appt.id,
                    )
                except (AppError, FieldValidationError) as exc:
                    msg = exc.message if isinstance(exc, AppError) else next(iter(exc.fields.values()))
                    unmoved.append(
                        UnmovedAppointmentOut(
                            appointment_id=appt.id,
                            code=appt.code,
                            local_date=s_local.date().isoformat(),
                            local_start_time=s_local.strftime("%H:%M"),
                            reason=msg,
                        )
                    )
                    kept_ids.append(appt.id)
                    continue

                appt_before = appointment_snapshot(appt)
                appt.staff_id = payload.new_staff_id
                appt.updated_by_staff_id = ctx.staff_id
                db.flush()
                write_audit(
                    db,
                    ctx,
                    action="appointment.reassign_move",
                    entity_type="appointment",
                    entity_id=appt.id,
                    before=appt_before,
                    after=appointment_snapshot(appt),
                    patient_id=appt.patient_id,
                    episode_id=ep.id,
                    reason=payload.reason,
                )
                moved_ids.append(appt.id)
        else:
            kept_ids = [a.id for a in future_appts]

    write_audit(
        db,
        ctx,
        action="episode.reassign_clinician",
        entity_type="episode",
        entity_id=ep.id,
        before={
            "role": payload.role.value,
            "staff_id": primary_old_staff.id if primary_old_staff else None,
            "staff_name": primary_old_staff.full_name if primary_old_staff else None,
            "clinicians": before_clinicians,
        },
        after={
            "role": payload.role.value,
            "staff_id": new_staff.id,
            "staff_name": new_staff.full_name,
            "new_staff_id": payload.new_staff_id,
            "clinicians": [
                {
                    "id": new_row.id,
                    "staff_id": new_staff.id,
                    "staff_name": new_staff.full_name,
                    "role": new_row.role,
                    "to_at": None,
                }
            ],
            "moved_appointment_ids": moved_ids,
            "kept_appointment_ids": kept_ids,
            "unmoved_count": len(unmoved),
        },
        patient_id=ep.patient_id,
        episode_id=ep.id,
        reason=payload.reason,
    )
    db.commit()
    return ReassignClinicianResponseOut(
        episode=episode_to_out(db, ep),
        moved_appointment_ids=moved_ids,
        kept_appointment_ids=kept_ids,
        unmoved_appointments=unmoved,
    )
