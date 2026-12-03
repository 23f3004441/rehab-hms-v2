"""Admin role and permission grid endpoints."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.errors import AppError
from app.core.permissions import LEVEL_RANK, CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID

PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]
from app.db.deps import get_db
from app.models.foundation import Permission, Role, RolePermission, StaffRole
from app.schemas.admin import (
    PermissionItemOut,
    RoleCreateRequest,
    RoleGridResponse,
    RoleOut,
    RolePermissionsPutRequest,
    RoleUpdateRequest,
)

router = APIRouter(dependencies=[Depends(enforce_csrf)])


def _role_out(session: Session, role: Role) -> RoleOut:
    staff_count = int(
        session.scalar(select(func.count(StaffRole.id)).where(StaffRole.role_id == role.id)) or 0
    )
    if role.name == "Admin":
        perms = {
            p.key: p.max_level
            for p in session.scalars(select(Permission)).all()
        }
    else:
        rows = session.execute(
            select(Permission.key, RolePermission.level)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role.id)
        ).all()
        perms = {key: level for key, level in rows}

    return RoleOut(
        id=role.id,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        is_active=role.is_active,
        assigned_staff_count=staff_count,
        permissions=perms,
    )


def _permission_catalogue(session: Session) -> list[PermissionItemOut]:
    rows = session.scalars(select(Permission).order_by(Permission.area.asc(), Permission.id.asc())).all()
    return [
        PermissionItemOut(
            id=p.id,
            key=p.key,
            area=p.area,
            label=p.label,
            kind=p.kind,
            max_level=p.max_level,
        )
        for p in rows
    ]


@router.get("/api/permissions", response_model=list[PermissionItemOut])
def list_permissions(
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[PermissionItemOut]:
    return _permission_catalogue(db)


@router.get("/api/roles", response_model=list[RoleOut])
def list_roles(
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> list[RoleOut]:
    roles = db.scalars(select(Role).order_by(Role.id.asc())).all()
    return [_role_out(db, role) for role in roles]


@router.post("/api/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RoleOut:
    name = payload.name.strip()
    if not name:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_NAME", "Role name is required")
    role = Role(
        name=name,
        description=payload.description.strip() if payload.description else None,
        is_system=False,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(role)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_ROLE", f"Role {name!r} already exists") from exc

    write_audit(
        db,
        ctx,
        action="role.create",
        entity_type="role",
        entity_id=role.id,
        after={"name": role.name, "description": role.description, "is_system": False},
    )
    db.commit()
    return _role_out(db, role)


@router.patch("/api/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: PositiveId,
    payload: RoleUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RoleOut:
    role = db.get(Role, role_id)
    if role is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ROLE_NOT_FOUND", "Role not found")

    before = {"name": role.name, "description": role.description}
    if payload.name is not None:
        new_name = payload.name.strip()
        if new_name != role.name:
            if role.is_system:
                raise AppError(status.HTTP_409_CONFLICT, "SYSTEM_ROLE_LOCKED", "System roles cannot be renamed")
            role.name = new_name

    if payload.description is not None:
        if role.name == "Admin":
            raise AppError(status.HTTP_409_CONFLICT, "ADMIN_ROLE_LOCKED", "Admin role cannot be modified")
        role.description = payload.description.strip() or None

    role.updated_by_staff_id = ctx.staff_id
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_ROLE", f"Role {role.name!r} already exists") from exc

    write_audit(
        db,
        ctx,
        action="role.update",
        entity_type="role",
        entity_id=role.id,
        before=before,
        after={"name": role.name, "description": role.description},
    )
    db.commit()
    return _role_out(db, role)


@router.post("/api/roles/{role_id}/deactivate", response_model=RoleOut)
def deactivate_role(
    role_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RoleOut:
    role = db.get(Role, role_id)
    if role is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ROLE_NOT_FOUND", "Role not found")
    if role.is_system or role.name == "Admin":
        raise AppError(status.HTTP_409_CONFLICT, "SYSTEM_ROLE_LOCKED", "System roles cannot be deactivated")

    assigned = int(db.scalar(select(func.count(StaffRole.id)).where(StaffRole.role_id == role.id)) or 0)
    if assigned > 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ROLE_HAS_STAFF",
            "Cannot deactivate a role that still has staff members assigned",
        )

    before = {"is_active": role.is_active}
    role.is_active = False
    role.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="role.deactivate",
        entity_type="role",
        entity_id=role.id,
        before=before,
        after={"is_active": False},
    )
    db.commit()
    return _role_out(db, role)


@router.post("/api/roles/{role_id}/reactivate", response_model=RoleOut)
def reactivate_role(
    role_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RoleOut:
    role = db.get(Role, role_id)
    if role is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ROLE_NOT_FOUND", "Role not found")
    before = {"is_active": role.is_active}
    role.is_active = True
    role.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="role.reactivate",
        entity_type="role",
        entity_id=role.id,
        before=before,
        after={"is_active": True},
    )
    db.commit()
    return _role_out(db, role)


@router.get("/api/roles/{role_id}/permissions", response_model=RoleGridResponse)
def get_role_permissions(
    role_id: PositiveId,
    _ctx: CurrentUser = Depends(require_permission("admin", "view")),
    db: Session = Depends(get_db),
) -> RoleGridResponse:
    role = db.get(Role, role_id)
    if role is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ROLE_NOT_FOUND", "Role not found")
    return RoleGridResponse(role=_role_out(db, role), catalogue=_permission_catalogue(db))


@router.put("/api/roles/{role_id}/permissions", response_model=RoleGridResponse)
def update_role_permissions(
    role_id: PositiveId,
    payload: RolePermissionsPutRequest,
    ctx: CurrentUser = Depends(require_permission("admin", "edit")),
    db: Session = Depends(get_db),
) -> RoleGridResponse:
    role = db.get(Role, role_id)
    if role is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "ROLE_NOT_FOUND", "Role not found")
    if role.name == "Admin":
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ADMIN_ROLE_LOCKED",
            "Admin role always holds all permissions and cannot be edited",
        )

    perms_by_key = {p.key: p for p in db.scalars(select(Permission)).all()}
    before_out = _role_out(db, role).permissions

    desired: dict[int, str] = {}
    for entry in payload.grants:
        perm = perms_by_key.get(entry.permission_key)
        if perm is None:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "UNKNOWN_PERMISSION",
                f"Unknown permission key: {entry.permission_key!r}",
            )
        lvl = entry.level.value if hasattr(entry.level, "value") else str(entry.level)
        if lvl == "none":
            continue
        if perm.kind == "access" and lvl not in {"view", "edit"}:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_PERMISSION_LEVEL",
                f"Access permission {perm.key!r} allows only view or edit",
            )
        if perm.kind in {"approval", "scope"} and lvl != "yes":
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_PERMISSION_LEVEL",
                f"{perm.kind.title()} permission {perm.key!r} allows only level 'yes'",
            )
        if LEVEL_RANK[lvl] > LEVEL_RANK[perm.max_level]:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "EXCEEDS_MAX_LEVEL",
                f"Permission {perm.key!r} max level is {perm.max_level}",
            )
        desired[perm.id] = lvl

    existing_rows = db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
    existing_by_pid = {rp.permission_id: rp for rp in existing_rows}

    for pid, rp in existing_by_pid.items():
        if pid not in desired:
            db.delete(rp)
    db.flush()

    for pid, lvl in desired.items():
        if pid in existing_by_pid:
            rp = existing_by_pid[pid]
            rp.level = lvl
            rp.updated_by_staff_id = ctx.staff_id
        else:
            db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=pid,
                    level=lvl,
                    created_by_staff_id=ctx.staff_id,
                    updated_by_staff_id=ctx.staff_id,
                )
            )
    db.flush()

    after_role = _role_out(db, role)
    write_audit(
        db,
        ctx,
        action="role.permissions_update",
        entity_type="role",
        entity_id=role.id,
        before={"permissions": before_out},
        after={"permissions": after_role.permissions},
    )
    db.commit()
    return RoleGridResponse(role=after_role, catalogue=_permission_catalogue(db))
