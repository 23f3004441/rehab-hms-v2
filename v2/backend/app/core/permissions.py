"""Server-side RBAC permission resolution, dependencies, and menu computation."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import SESSION_COOKIE_NAME, ensure_utc, utc_now
from app.core.errors import AppError
from app.core.security import hash_session_token
from app.db.deps import get_db
from app.models.enums import PermissionKind, StaffStatus
from app.models.foundation import (
    AuthSession,
    Branch,
    Permission,
    Role,
    RolePermission,
    Staff,
    StaffBranch,
    StaffRole,
    UserAccount,
)

LEVEL_RANK: dict[str, int] = {
    "none": 0,
    "view": 1,
    "edit": 2,
    "yes": 3,
}

MENU_ORDER: tuple[str, ...] = (
    "Home",
    "Patients",
    "Calendar",
    "Inpatient",
    "Billing",
    "Pharmacy",
    "Lab",
    "Reports",
    "Admin",
)


@dataclass(frozen=True)
class RoleGrant:
    role_id: int
    role_name: str
    is_system: bool
    permissions: dict[str, str]


@dataclass(frozen=True)
class CurrentUser:
    session_id: int
    staff_id: int
    user_account_id: int
    username: str
    full_name: str
    branch_id: int
    branch_name: str
    branch_timezone: str
    must_change_password: bool
    roles: tuple[RoleGrant, ...]
    permissions: dict[str, str]
    menu: tuple[str, ...]
    ip: str | None = None

    @property
    def role_names(self) -> tuple[str, ...]:
        return tuple(r.role_name for r in self.roles)

    @property
    def is_admin(self) -> bool:
        return "Admin" in self.role_names

    def level_for(self, key: str) -> str:
        return self.permissions.get(key, "none")

    def has_permission(self, key: str, min_level: str = "view") -> bool:
        return LEVEL_RANK.get(self.level_for(key), 0) >= LEVEL_RANK.get(min_level, 99)

    def has_approval(self, key: str) -> bool:
        return self.level_for(key) == "yes"

    def has_scope(self, key: str) -> bool:
        return self.level_for(key) == "yes"


def compute_menu(permissions: dict[str, str], *, must_change_password: bool = False) -> list[str]:
    """Compute allowed top-level sidebar items in canonical order."""
    if must_change_password:
        return []

    def _can(key: str) -> bool:
        return LEVEL_RANK.get(permissions.get(key, "none"), 0) >= LEVEL_RANK["view"]

    allowed: list[str] = ["Home"]
    if _can("patients.list") or _can("patients.register"):
        allowed.append("Patients")
    if _can("calendar.book"):
        allowed.append("Calendar")
    if _can("inpatient.admit") or _can("inpatient.ward"):
        allowed.append("Inpatient")
    if _can("billing.collect") or _can("billing.view") or _can("billing.catalogue"):
        allowed.append("Billing")
    if _can("pharmacy"):
        allowed.append("Pharmacy")
    if _can("lab"):
        allowed.append("Lab")
    if _can("reports"):
        allowed.append("Reports")
    if _can("admin"):
        allowed.append("Admin")
    return allowed


def _resolve_client_ip(request: Request) -> str | None:
    if request.client:
        return request.client.host
    return None


def _resolve_active_branch(session: Session, staff_id: int) -> Branch:
    assigned = session.scalar(
        select(Branch)
        .join(StaffBranch, StaffBranch.branch_id == Branch.id)
        .where(StaffBranch.staff_id == staff_id, Branch.is_active.is_(True))
        .order_by(Branch.id.asc())
        .limit(1)
    )
    if assigned is not None:
        return assigned
    fallback = session.scalar(
        select(Branch).where(Branch.is_active.is_(True)).order_by(Branch.id.asc()).limit(1)
    )
    if fallback is None:
        raise AppError(status.HTTP_500_INTERNAL_SERVER_ERROR, "NO_ACTIVE_BRANCH", "No active branch configured")
    return fallback


def build_user_context(
    session: Session,
    *,
    session_id: int,
    account: UserAccount,
    staff: Staff,
    ip: str | None = None,
) -> CurrentUser:
    """Resolve active roles, highest effective permission levels, branch, and menu."""
    rows = session.execute(
        select(Role.id, Role.name, Role.is_system, Permission.key, RolePermission.level)
        .join(StaffRole, StaffRole.role_id == Role.id)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, Permission.id == RolePermission.permission_id)
        .where(StaffRole.staff_id == staff.id, Role.is_active.is_(True))
        .order_by(Role.id.asc())
    ).all()

    roles_map: dict[int, tuple[str, bool, dict[str, str]]] = {}
    effective: dict[str, str] = {}
    for role_id, role_name, is_system, perm_key, level in rows:
        if role_id not in roles_map:
            roles_map[role_id] = (role_name, bool(is_system), {})
        if perm_key and level:
            roles_map[role_id][2][perm_key] = level
            if LEVEL_RANK.get(level, 0) > LEVEL_RANK.get(effective.get(perm_key, "none"), 0):
                effective[perm_key] = level

    if any(name == "Admin" for name, _sys, _p in roles_map.values()):
        all_perms = session.execute(select(Permission.key, Permission.max_level)).all()
        for perm_key, max_level in all_perms:
            if LEVEL_RANK.get(max_level, 0) > LEVEL_RANK.get(effective.get(perm_key, "none"), 0):
                effective[perm_key] = max_level
        for r_id, (r_name, r_sys, r_perms) in list(roles_map.items()):
            if r_name == "Admin":
                for perm_key, max_level in all_perms:
                    r_perms[perm_key] = max_level

    branch = _resolve_active_branch(session, staff.id)
    role_grants = tuple(
        RoleGrant(role_id=r_id, role_name=r_name, is_system=r_sys, permissions=r_perms)
        for r_id, (r_name, r_sys, r_perms) in roles_map.items()
    )
    menu = tuple(compute_menu(effective, must_change_password=account.must_change_password))
    return CurrentUser(
        session_id=session_id,
        staff_id=staff.id,
        user_account_id=account.id,
        username=account.username,
        full_name=staff.full_name,
        branch_id=branch.id,
        branch_name=branch.name,
        branch_timezone=branch.timezone,
        must_change_password=account.must_change_password,
        roles=role_grants,
        permissions=effective,
        menu=menu,
        ip=ip,
    )


def load_current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """Resolve and validate auth_session cookie, user_account, and staff."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "NOT_AUTHENTICATED", "Authentication required")

    token_hash = hash_session_token(raw_token)
    auth_row = db.execute(
        select(AuthSession, UserAccount, Staff)
        .join(UserAccount, UserAccount.id == AuthSession.user_account_id)
        .join(Staff, Staff.id == UserAccount.staff_id)
        .where(AuthSession.token_hash == token_hash)
    ).first()
    if auth_row is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_SESSION", "Session is invalid")

    auth_session, account, staff = auth_row
    now = utc_now()
    if auth_session.revoked_at is not None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "SESSION_REVOKED", "Session has been revoked")
    expires_at = ensure_utc(auth_session.expires_at)
    if expires_at is None or expires_at <= now:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "SESSION_EXPIRED", "Session has expired")
    if not account.is_active:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "ACCOUNT_INACTIVE", "Account is inactive")
    if staff.status != StaffStatus.ACTIVE.value:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "STAFF_INACTIVE", "Staff record is inactive")

    return build_user_context(
        db,
        session_id=auth_session.id,
        account=account,
        staff=staff,
        ip=_resolve_client_ip(request),
    )


def get_current_user_allow_pw_change(
    ctx: CurrentUser = Depends(load_current_user),
) -> CurrentUser:
    """Authenticated user context even when must_change_password is true."""
    return ctx


def get_current_user(
    ctx: CurrentUser = Depends(load_current_user),
) -> CurrentUser:
    """Authenticated user context blocked until must_change_password is cleared."""
    if ctx.must_change_password:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PASSWORD_CHANGE_REQUIRED",
            "Password change required before continuing",
        )
    return ctx


def require_permission(key: str, min_level: str = "view") -> Callable[..., CurrentUser]:
    """Dependency enforcing access permission `key` at >= `min_level`."""

    def _dependency(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not ctx.has_permission(key, min_level):
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PERMISSION_DENIED",
                f"Missing permission {key} ({min_level})",
            )
        return ctx

    return _dependency


def require_approval(key: str) -> Callable[..., CurrentUser]:
    """Dependency enforcing approval permission `key` == yes."""

    def _dependency(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not ctx.has_approval(key):
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "APPROVAL_REQUIRED",
                f"Missing approval permission {key}",
            )
        return ctx

    return _dependency


def require_scope(key: str) -> Callable[..., CurrentUser]:
    """Dependency enforcing scope permission `key` == yes."""

    def _dependency(ctx: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not ctx.has_scope(key):
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "SCOPE_DENIED",
                f"Missing scope permission {key}",
            )
        return ctx

    return _dependency
