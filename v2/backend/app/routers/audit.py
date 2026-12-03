"""Read-only audit log query API."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, require_permission
from app.core.validation import MAX_POSITIVE_ID, escape_like, validate_search_query
from app.db.deps import get_db
from app.models.foundation import AuditLog, Staff
from app.schemas.audit import AuditEntryOut, AuditPageOut

router = APIRouter()


@router.get("/api/audit", response_model=AuditPageOut)
def list_audit_log(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    staff_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    entity_type: str | None = Query(default=None, max_length=100),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    action: str | None = Query(default=None, max_length=100),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=50, ge=1, le=50),
    ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> AuditPageOut:
    """List audit entries newest first with filtering and 50-row pages."""
    stmt = select(AuditLog, Staff.full_name).outerjoin(Staff, Staff.id == AuditLog.staff_id)
    count_stmt = select(func.count(AuditLog.id)).outerjoin(Staff, Staff.id == AuditLog.staff_id)

    tz = ZoneInfo(ctx.branch_timezone)
    filters = []
    if date_from is not None:
        start_utc = datetime.combine(date_from, time.min, tzinfo=tz).astimezone(timezone.utc)
        filters.append(AuditLog.at >= start_utc)
    if date_to is not None:
        end_utc = datetime.combine(date_to, time.max, tzinfo=tz).astimezone(timezone.utc)
        filters.append(AuditLog.at <= end_utc)
    if staff_id is not None:
        filters.append(AuditLog.staff_id == staff_id)
    clean_entity = validate_search_query(entity_type)
    if clean_entity:
        filters.append(AuditLog.entity_type == clean_entity)
    if patient_id is not None:
        filters.append(AuditLog.patient_id == patient_id)
    clean_action = validate_search_query(action)
    if clean_action:
        filters.append(AuditLog.action.ilike(f"%{escape_like(clean_action)}%", escape="\\"))
    clean_q = validate_search_query(q)
    if clean_q:
        pattern = f"%{escape_like(clean_q)}%"
        filters.append(
            or_(
                AuditLog.action.ilike(pattern, escape="\\"),
                AuditLog.entity_type.ilike(pattern, escape="\\"),
                AuditLog.reason.ilike(pattern, escape="\\"),
                Staff.full_name.ilike(pattern, escape="\\"),
                cast(AuditLog.before_json, String).ilike(pattern, escape="\\"),
                cast(AuditLog.after_json, String).ilike(pattern, escape="\\"),
            )
        )

    for cond in filters:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.execute(
        stmt.order_by(AuditLog.at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        AuditEntryOut(
            id=entry.id,
            at=entry.at,
            staff_id=entry.staff_id,
            staff_name=staff_name,
            user_account_id=entry.user_account_id,
            branch_id=entry.branch_id,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            patient_id=entry.patient_id,
            episode_id=entry.episode_id,
            before_json=entry.before_json,
            after_json=entry.after_json,
            reason=entry.reason,
            ip=entry.ip,
        )
        for entry, staff_name in rows
    ]
    return AuditPageOut(items=items, total=total, page=page, page_size=page_size)
