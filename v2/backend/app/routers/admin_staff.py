"""Admin staff management endpoints with last-admin protection and session revocation."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf, generate_temporary_password, hash_password
from app.core.validation import MAX_POSITIVE_ID, escape_like, validate_search_query

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]
from app.db.codes import CODE_PREFIXES, next_code
from app.db.deps import get_db
from app.models.enums import StaffStatus
from app.models.foundation import (
    AuthSession,
    Branch,
    Department,
    Role,
    Staff,
    StaffBranch,
    StaffRole,
    UserAccount,
)
from app.schemas.admin import (
    BranchRefOut,
    ResetPasswordResponse,
    RoleBadgeOut,
    StaffBranchesUpdateRequest,
    StaffCreateRequest,
    StaffCreateResponse,
    StaffOut,
    StaffRolesUpdateRequest,
    StaffStatusChangeRequest,
    StaffUpdateRequest,
)

router = APIRouter(dependencies=[Depends(enforce_csrf)])


def _staff_snapshot(session: Session, staff: Staff) -> dict:
    account = session.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
    roles = session.scalars(
        select(Role).join(StaffRole, StaffRole.role_id == Role.id).where(StaffRole.staff_id == staff.id)
    ).all()
    branches = session.scalars(
        select(Branch).join(StaffBranch, StaffBranch.branch_id == Branch.id).where(StaffBranch.staff_id == staff.id)
    ).all()
    return {
        "id": staff.id,
        "code": staff.code,
        "full_name": staff.full_name,
        "username": account.username if account else None,
        "phone": staff.phone,
        "email": staff.email,
        "designation": staff.designation,
        "registration_no": staff.registration_no,
        "joined_on": staff.joined_on,
        "department_id": staff.department_id,
        "employment_type": staff.employment_type,
        "weekly_off": staff.weekly_off,
        "status": staff.status,
        "role_ids": [r.id for r in roles],
        "branch_ids": [b.id for b in branches],
    }


def db_dept(session: Session, department_id: int | None) -> Department | None:
    return session.get(Department, department_id) if department_id else None


def _check_department(session: Session, ctx: CurrentUser, department_id: int | None) -> None:
    if department_id is None:
        return
    dept = session.get(Department, department_id)
    if dept is None or dept.branch_id != ctx.branch_id or not dept.is_active:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "DEPARTMENT_NOT_FOUND", "Choose a department that exists in this centre"
        )


def _to_staff_out(session: Session, staff: Staff) -> StaffOut:
    account = session.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
    roles = session.scalars(
        select(Role)
        .join(StaffRole, StaffRole.role_id == Role.id)
        .where(StaffRole.staff_id == staff.id)
        .order_by(Role.name.asc())
    ).all()
    branches = session.scalars(
        select(Branch)
        .join(StaffBranch, StaffBranch.branch_id == Branch.id)
        .where(StaffBranch.staff_id == staff.id)
        .order_by(Branch.id.asc())
    ).all()
    dept = db_dept(session, staff.department_id)
    return StaffOut(
        id=staff.id,
        code=staff.code,
        full_name=staff.full_name,
        username=account.username if account else None,
        phone=staff.phone,
        email=staff.email,
        designation=staff.designation,
        registration_no=staff.registration_no,
        joined_on=staff.joined_on,
        department_id=staff.department_id,
        department_name=dept.name if dept else None,
        employment_type=staff.employment_type,
        weekly_off=[d for d in (staff.weekly_off or "").split(",") if d],
        status=staff.status,
        must_change_password=account.must_change_password if account else None,
        deactivated_at=staff.deactivated_at,
        deactivated_reason=staff.deactivated_reason,
        roles=[RoleBadgeOut(id=r.id, name=r.name, is_active=r.is_active) for r in roles],
        branches=[BranchRefOut(id=b.id, code=b.code, name=b.name, is_active=b.is_active) for b in branches],
    )


def _count_other_active_admins(session: Session, exclude_staff_id: int) -> int:
    return int(
        session.scalar(
            select(func.count(func.distinct(Staff.id)))
            .join(UserAccount, UserAccount.staff_id == Staff.id)
            .join(StaffRole, StaffRole.staff_id == Staff.id)
            .join(Role, Role.id == StaffRole.role_id)
            .where(
                Staff.id != exclude_staff_id,
                Staff.status == StaffStatus.ACTIVE.value,
                UserAccount.is_active.is_(True),
                Role.name == "Admin",
                Role.is_active.is_(True),
            )
        )
        or 0
    )


def _staff_holds_admin(session: Session, staff_id: int) -> bool:
    return (
        session.scalar(
            select(StaffRole.id)
            .join(Role, Role.id == StaffRole.role_id)
            .where(StaffRole.staff_id == staff_id, Role.name == "Admin", Role.is_active.is_(True))
        )
        is not None
    )


def _validate_roles(session: Session, role_ids: list[int]) -> list[Role]:
    if not role_ids:
        return []
    unique_ids = list(dict.fromkeys(role_ids))
    roles = session.scalars(select(Role).where(Role.id.in_(unique_ids))).all()
    if len(roles) != len(unique_ids):
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_ROLE", "One or more roles do not exist")
    for role in roles:
        if not role.is_active:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INACTIVE_ROLE",
                f"Role {role.name!r} is inactive",
            )
    return roles


def _validate_branches(session: Session, branch_ids: list[int], default_branch_id: int) -> list[int]:
    ids = list(dict.fromkeys(branch_ids)) if branch_ids else [default_branch_id]
    found = set(session.scalars(select(Branch.id).where(Branch.id.in_(ids), Branch.is_active.is_(True))).all())
    if len(found) != len(ids):
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_BRANCH", "One or more branches are invalid or inactive")
    return ids


def _sync_roles(session: Session, staff_id: int, role_ids: list[int], actor_staff_id: int) -> None:
    roles = _validate_roles(session, role_ids)
    new_id_set = {r.id for r in roles}
    admin_role = session.scalar(select(Role).where(Role.name == "Admin"))
    if (
        admin_role is not None
        and _staff_holds_admin(session, staff_id)
        and admin_role.id not in new_id_set
        and _count_other_active_admins(session, staff_id) == 0
    ):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "LAST_ADMIN",
            "Cannot remove the Admin role from the last active administrator",
        )

    existing_rows = session.scalars(select(StaffRole).where(StaffRole.staff_id == staff_id)).all()
    existing_ids = {sr.role_id for sr in existing_rows}
    for sr in existing_rows:
        if sr.role_id not in new_id_set:
            session.delete(sr)
    session.flush()
    for r_id in new_id_set - existing_ids:
        session.add(StaffRole(staff_id=staff_id, role_id=r_id, created_by_staff_id=actor_staff_id))


def _sync_branches(session: Session, staff_id: int, branch_ids: list[int], default_branch_id: int, actor_staff_id: int) -> None:
    target_ids = _validate_branches(session, branch_ids, default_branch_id)
    target_set = set(target_ids)
    existing_rows = session.scalars(select(StaffBranch).where(StaffBranch.staff_id == staff_id)).all()
    existing_ids = {sb.branch_id for sb in existing_rows}
    for sb in existing_rows:
        if sb.branch_id not in target_set:
            session.delete(sb)
    session.flush()
    for b_id in target_set - existing_ids:
        session.add(StaffBranch(staff_id=staff_id, branch_id=b_id, created_by_staff_id=actor_staff_id))


def _revoke_staff_sessions(session: Session, staff_id: int, revoked_by_staff_id: int) -> int:
    account = session.scalar(select(UserAccount).where(UserAccount.staff_id == staff_id))
    if account is None:
        return 0
    now = utc_now()
    active = session.scalars(
        select(AuthSession).where(
            AuthSession.user_account_id == account.id,
            AuthSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active:
        sess.revoked_at = now
        sess.revoked_by_staff_id = revoked_by_staff_id
    return len(active)


@router.get("/api/branches", response_model=list[BranchRefOut])
def list_branches(
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[BranchRefOut]:
    rows = db.scalars(select(Branch).order_by(Branch.id.asc())).all()
    return [BranchRefOut(id=b.id, code=b.code, name=b.name, is_active=b.is_active) for b in rows]


@router.get("/api/staff", response_model=list[StaffOut])
def list_staff(
    q: str | None = Query(default=None, max_length=100),
    status_filter: StaffStatus | None = Query(default=None, alias="status"),
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[StaffOut]:
    stmt = select(Staff).outerjoin(UserAccount, UserAccount.staff_id == Staff.id)
    if status_filter is not None:
        stmt = stmt.where(Staff.status == status_filter.value)
    clean_q = validate_search_query(q)
    if clean_q:
        pattern = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(
            or_(
                Staff.full_name.ilike(pattern, escape="\\"),
                Staff.code.ilike(pattern, escape="\\"),
                Staff.phone.ilike(pattern, escape="\\"),
                Staff.email.ilike(pattern, escape="\\"),
                UserAccount.username.ilike(pattern, escape="\\"),
            )
        )
    rows = db.scalars(stmt.order_by(Staff.id.asc())).all()
    return [_to_staff_out(db, s) for s in rows]


@router.post("/api/staff", response_model=StaffCreateResponse, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffCreateResponse:
    clean_username = payload.username.strip()
    if not clean_username:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_USERNAME", "Username is required")

    dup = db.scalar(select(UserAccount.id).where(func.lower(UserAccount.username) == clean_username.lower()))
    if dup is not None:
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_USERNAME", f"Username {clean_username!r} is already taken")

    roles = _validate_roles(db, payload.role_ids)
    branch_ids = _validate_branches(db, payload.branch_ids, ctx.branch_id)
    _check_department(db, ctx, payload.department_id)
    temp_pw = generate_temporary_password()

    staff = Staff(
        code=next_code(db, CODE_PREFIXES["staff"]),
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        designation=payload.designation.strip() if payload.designation else None,
        registration_no=payload.registration_no.strip() if payload.registration_no else None,
        joined_on=payload.joined_on,
        department_id=payload.department_id,
        employment_type=payload.employment_type.value if payload.employment_type else None,
        weekly_off=",".join(payload.weekly_off) if payload.weekly_off else None,
        status=StaffStatus.ACTIVE.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(staff)
    db.flush()

    account = UserAccount(
        staff_id=staff.id,
        username=clean_username,
        password_hash=hash_password(temp_pw),
        is_active=True,
        must_change_password=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(account)

    for role in roles:
        db.add(StaffRole(staff_id=staff.id, role_id=role.id, created_by_staff_id=ctx.staff_id))
    for b_id in branch_ids:
        db.add(StaffBranch(staff_id=staff.id, branch_id=b_id, created_by_staff_id=ctx.staff_id))

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "STAFF_CONFLICT", "Could not create staff record") from exc

    write_audit(
        db,
        ctx,
        action="staff.create",
        entity_type="staff",
        entity_id=staff.id,
        after=_staff_snapshot(db, staff),
    )
    db.commit()
    return StaffCreateResponse(staff=_to_staff_out(db, staff), temporary_password=temp_pw)


@router.patch("/api/staff/{staff_id}", response_model=StaffOut)
def update_staff(
    staff_id: PositiveId,
    payload: StaffUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffOut:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")

    before = _staff_snapshot(db, staff)
    if payload.full_name is not None:
        staff.full_name = payload.full_name.strip()
    if payload.phone is not None:
        staff.phone = payload.phone.strip() or None
    if payload.email is not None:
        staff.email = payload.email.strip() or None
    if payload.designation is not None:
        staff.designation = payload.designation.strip() or None
    if payload.registration_no is not None:
        staff.registration_no = payload.registration_no.strip() or None
    if payload.joined_on is not None:
        staff.joined_on = payload.joined_on
    sent = payload.model_fields_set
    if "department_id" in sent:
        _check_department(db, ctx, payload.department_id)
        staff.department_id = payload.department_id
    if "employment_type" in sent:
        staff.employment_type = payload.employment_type.value if payload.employment_type else None
    if "weekly_off" in sent:
        staff.weekly_off = ",".join(payload.weekly_off) if payload.weekly_off else None
    staff.updated_by_staff_id = ctx.staff_id

    if payload.role_ids is not None:
        _sync_roles(db, staff.id, payload.role_ids, ctx.staff_id)
    if payload.branch_ids is not None:
        _sync_branches(db, staff.id, payload.branch_ids, ctx.branch_id, ctx.staff_id)

    db.flush()
    write_audit(
        db,
        ctx,
        action="staff.update",
        entity_type="staff",
        entity_id=staff.id,
        before=before,
        after=_staff_snapshot(db, staff),
    )
    db.commit()
    return _to_staff_out(db, staff)


@router.put("/api/staff/{staff_id}/roles", response_model=StaffOut)
def update_staff_roles(
    staff_id: PositiveId,
    payload: StaffRolesUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffOut:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")

    before = _staff_snapshot(db, staff)
    _sync_roles(db, staff.id, payload.role_ids, ctx.staff_id)
    staff.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="staff.assign_roles",
        entity_type="staff",
        entity_id=staff.id,
        before=before,
        after=_staff_snapshot(db, staff),
    )
    db.commit()
    return _to_staff_out(db, staff)


@router.put("/api/staff/{staff_id}/branches", response_model=StaffOut)
def update_staff_branches(
    staff_id: PositiveId,
    payload: StaffBranchesUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffOut:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")

    before = _staff_snapshot(db, staff)
    _sync_branches(db, staff.id, payload.branch_ids, ctx.branch_id, ctx.staff_id)
    staff.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="staff.assign_branches",
        entity_type="staff",
        entity_id=staff.id,
        before=before,
        after=_staff_snapshot(db, staff),
    )
    db.commit()
    return _to_staff_out(db, staff)


@router.post("/api/staff/{staff_id}/deactivate", response_model=StaffOut)
def deactivate_staff(
    staff_id: PositiveId,
    payload: StaffStatusChangeRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffOut:
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "REASON_REQUIRED", "Deactivation reason is required")

    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")
    if staff.status == StaffStatus.INACTIVE.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_INACTIVE", "Staff member is already inactive")

    if _staff_holds_admin(db, staff.id) and _count_other_active_admins(db, staff.id) == 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "LAST_ADMIN",
            "Cannot deactivate the last active administrator",
        )

    before = _staff_snapshot(db, staff)
    now = utc_now()
    staff.status = StaffStatus.INACTIVE.value
    staff.deactivated_at = now
    staff.deactivated_reason = reason
    staff.updated_by_staff_id = ctx.staff_id

    account = db.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
    if account is not None:
        account.is_active = False
        account.updated_by_staff_id = ctx.staff_id

    revoked_sessions = _revoke_staff_sessions(db, staff.id, ctx.staff_id)
    db.flush()

    write_audit(
        db,
        ctx,
        action="staff.deactivate",
        entity_type="staff",
        entity_id=staff.id,
        before=before,
        after={**_staff_snapshot(db, staff), "revoked_sessions": revoked_sessions},
        reason=reason,
    )
    db.commit()
    return _to_staff_out(db, staff)


@router.post("/api/staff/{staff_id}/reactivate", response_model=StaffOut)
def reactivate_staff(
    staff_id: PositiveId,
    payload: StaffStatusChangeRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> StaffOut:
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "REASON_REQUIRED", "Reactivation reason is required")

    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")

    before = _staff_snapshot(db, staff)
    staff.status = StaffStatus.ACTIVE.value
    staff.deactivated_at = None
    staff.deactivated_reason = None
    staff.updated_by_staff_id = ctx.staff_id

    account = db.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
    if account is not None:
        account.is_active = True
        account.failed_attempts = 0
        account.locked_until = None
        account.updated_by_staff_id = ctx.staff_id

    db.flush()
    write_audit(
        db,
        ctx,
        action="staff.reactivate",
        entity_type="staff",
        entity_id=staff.id,
        before=before,
        after=_staff_snapshot(db, staff),
        reason=reason,
    )
    db.commit()
    return _to_staff_out(db, staff)


@router.post("/api/staff/{staff_id}/reset-password", response_model=ResetPasswordResponse)
def reset_staff_password(
    staff_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> ResetPasswordResponse:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "STAFF_NOT_FOUND", "Staff member not found")

    account = db.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
    if account is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ACCOUNT_NOT_FOUND", "User account not found for staff")

    temp_pw = generate_temporary_password()
    account.password_hash = hash_password(temp_pw)
    account.must_change_password = True
    account.failed_attempts = 0
    account.locked_until = None
    account.updated_by_staff_id = ctx.staff_id
    revoked_sessions = _revoke_staff_sessions(db, staff.id, ctx.staff_id)
    db.flush()

    write_audit(
        db,
        ctx,
        action="staff.reset_password",
        entity_type="user_account",
        entity_id=account.id,
        after={"must_change_password": True, "revoked_sessions": revoked_sessions},
    )
    db.commit()
    return ResetPasswordResponse(staff_id=staff.id, temporary_password=temp_pw)
