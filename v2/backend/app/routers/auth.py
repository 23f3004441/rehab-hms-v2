"""Authentication, current-user profile (/api/me), and break-glass endpoints."""
from __future__ import annotations

from datetime import timedelta

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.validation import MAX_POSITIVE_ID
from app.core.config import (
    BREAK_GLASS_MINUTES,
    LOGIN_LOCKOUT_MINUTES,
    LOGIN_MAX_FAILURES,
    MIN_PASSWORD_LENGTH,
    SESSION_COOKIE_NAME,
    SESSION_TTL_HOURS,
    ensure_utc,
    get_cookie_secure,
    utc_now,
)
from app.core.errors import AppError
from app.core.permissions import (
    CurrentUser,
    build_user_context,
    get_current_user_allow_pw_change,
    require_scope,
)
from app.core.security import (
    enforce_csrf,
    generate_session_token,
    hash_password,
    hash_session_token,
    needs_password_rehash,
    verify_password,
)
from app.db.deps import get_db
from app.models.enums import StaffStatus
from app.models.foundation import AuthSession, Staff, UserAccount
from app.models.patients import Patient
from app.schemas.auth import (
    BreakGlassRequest,
    BreakGlassResponse,
    ChangePasswordRequest,
    LoginRequest,
    OkResponse,
    RoleSummaryOut,
    UserProfileOut,
)

router = APIRouter(dependencies=[Depends(enforce_csrf)])


def _to_profile_out(ctx: CurrentUser) -> UserProfileOut:
    return UserProfileOut(
        staff_id=ctx.staff_id,
        user_account_id=ctx.user_account_id,
        username=ctx.username,
        full_name=ctx.full_name,
        branch_id=ctx.branch_id,
        branch_name=ctx.branch_name,
        must_change_password=ctx.must_change_password,
        roles=[
            RoleSummaryOut(id=r.role_id, name=r.role_name, is_system=r.is_system)
            for r in ctx.roles
        ],
        permissions=ctx.permissions,
        menu=list(ctx.menu),
    )


@router.post("/api/auth/login", response_model=UserProfileOut)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserProfileOut:
    """Authenticate user with case-insensitive username, enforce lockout, issue HttpOnly cookie."""
    now = utc_now()
    client_ip = request.client.host if request.client else None
    clean_username = payload.username.strip()

    row = db.execute(
        select(UserAccount, Staff)
        .join(Staff, Staff.id == UserAccount.staff_id)
        .where(func.lower(UserAccount.username) == clean_username.lower())
    ).first()

    if row is None:
        write_audit(
            db,
            None,
            action="auth.login_failed",
            entity_type="user_account",
            entity_id=None,
            after={"username": clean_username},
            reason="invalid_credentials",
            ip=client_ip,
        )
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid username or password")

    account, staff = row
    locked_until = ensure_utc(account.locked_until)
    if locked_until is not None and locked_until > now:
        write_audit(
            db,
            None,
            action="auth.login_failed",
            entity_type="user_account",
            entity_id=account.id,
            after={"username": account.username, "locked_until": locked_until},
            reason="account_locked",
            staff_id=staff.id,
            user_account_id=account.id,
            ip=client_ip,
        )
        db.commit()
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "ACCOUNT_LOCKED",
            "Account is temporarily locked due to failed login attempts. Try again later.",
        )

    if not account.is_active or staff.status != StaffStatus.ACTIVE.value:
        write_audit(
            db,
            None,
            action="auth.login_failed",
            entity_type="user_account",
            entity_id=account.id,
            after={"username": account.username},
            reason="inactive",
            staff_id=staff.id,
            user_account_id=account.id,
            ip=client_ip,
        )
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid username or password")

    if not verify_password(account.password_hash, payload.password):
        # Reset stale counter if a prior lockout already expired
        base_failures = 0 if (locked_until is not None and locked_until <= now) else account.failed_attempts
        new_failures = base_failures + 1
        account.failed_attempts = new_failures
        if new_failures >= LOGIN_MAX_FAILURES:
            account.locked_until = now + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
            write_audit(
                db,
                None,
                action="auth.login_lockout",
                entity_type="user_account",
                entity_id=account.id,
                after={"failed_attempts": new_failures, "locked_until": account.locked_until},
                reason="max_failed_attempts",
                staff_id=staff.id,
                user_account_id=account.id,
                ip=client_ip,
            )
        else:
            account.locked_until = None
            write_audit(
                db,
                None,
                action="auth.login_failed",
                entity_type="user_account",
                entity_id=account.id,
                after={"username": account.username, "failed_attempts": new_failures},
                reason="invalid_credentials",
                staff_id=staff.id,
                user_account_id=account.id,
                ip=client_ip,
            )
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid username or password")

    if needs_password_rehash(account.password_hash):
        account.password_hash = hash_password(payload.password)

    account.failed_attempts = 0
    account.locked_until = None
    account.last_login_at = now

    raw_token = generate_session_token()
    expires_at = now + timedelta(hours=SESSION_TTL_HOURS)
    auth_session = AuthSession(
        user_account_id=account.id,
        token_hash=hash_session_token(raw_token),
        issued_at=now,
        expires_at=expires_at,
        ip=client_ip,
        user_agent=request.headers.get("user-agent"),
        created_by_staff_id=staff.id,
    )
    db.add(auth_session)
    db.flush()

    ctx = build_user_context(
        db,
        session_id=auth_session.id,
        account=account,
        staff=staff,
        ip=client_ip,
    )
    write_audit(
        db,
        ctx,
        action="auth.login_success",
        entity_type="auth_session",
        entity_id=auth_session.id,
        after={"username": account.username, "session_id": auth_session.id},
    )
    db.commit()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=SESSION_TTL_HOURS * 3600,
        httponly=True,
        samesite="lax",
        secure=get_cookie_secure(),
        path="/",
    )
    return _to_profile_out(ctx)


@router.post("/api/auth/logout", response_model=OkResponse)
def logout(
    response: Response,
    ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
    db: Session = Depends(get_db),
) -> OkResponse:
    """Revoke current session and clear cookie."""
    auth_session = db.get(AuthSession, ctx.session_id)
    if auth_session is not None and auth_session.revoked_at is None:
        auth_session.revoked_at = utc_now()
        auth_session.revoked_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="auth.logout",
        entity_type="auth_session",
        entity_id=ctx.session_id,
    )
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return OkResponse(ok=True)


@router.post("/api/auth/logout-all", response_model=OkResponse)
def logout_all(
    response: Response,
    ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
    db: Session = Depends(get_db),
) -> OkResponse:
    """Revoke every active session belonging to the authenticated user."""
    now = utc_now()
    active_sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_account_id == ctx.user_account_id,
            AuthSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now
        sess.revoked_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="auth.logout_all",
        entity_type="user_account",
        entity_id=ctx.user_account_id,
        after={"revoked_count": len(active_sessions)},
    )
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return OkResponse(ok=True)


@router.post("/api/auth/change-password", response_model=UserProfileOut)
def change_password(
    payload: ChangePasswordRequest,
    ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
    db: Session = Depends(get_db),
) -> UserProfileOut:
    """Verify current password, enforce complexity rules, clear must_change_password, and audit."""
    account = db.get(UserAccount, ctx.user_account_id)
    staff = db.get(Staff, ctx.staff_id)
    if account is None or staff is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_SESSION", "Account not found")

    if not verify_password(account.password_hash, payload.current_password):
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_PASSWORD", "Current password is incorrect")

    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "WEAK_PASSWORD",
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters",
        )
    if payload.new_password.strip().lower() == account.username.strip().lower():
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "PASSWORD_MATCHES_USERNAME",
            "Password must not equal username",
        )

    now = utc_now()
    account.password_hash = hash_password(payload.new_password)
    account.must_change_password = False
    account.password_changed_at = now
    account.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="auth.change_password",
        entity_type="user_account",
        entity_id=account.id,
        before={"must_change_password": ctx.must_change_password},
        after={"must_change_password": False, "password_changed_at": now},
    )
    db.commit()

    refreshed = build_user_context(
        db,
        session_id=ctx.session_id,
        account=account,
        staff=staff,
        ip=ctx.ip,
    )
    return _to_profile_out(refreshed)


@router.get("/api/me", response_model=UserProfileOut)
def get_me(
    ctx: CurrentUser = Depends(get_current_user_allow_pw_change),
) -> UserProfileOut:
    """Return authenticated staff profile, active roles, effective permissions, and menu."""
    return _to_profile_out(ctx)


@router.post("/api/patients/{patient_id}/break-glass", response_model=BreakGlassResponse)
def grant_break_glass(
    patient_id: Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)],
    payload: BreakGlassRequest,
    ctx: CurrentUser = Depends(require_scope("patients.break_glass")),
    db: Session = Depends(get_db),
) -> BreakGlassResponse:
    """Grant temporary 30-minute access to one patient via an audited break-glass record."""
    reason = payload.reason.strip()
    if len(reason) < 10:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REASON_TOO_SHORT",
            "Break-glass reason must be at least 10 characters",
        )
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found")

    row = write_audit(
        db,
        ctx,
        action="break_glass",
        entity_type="patient",
        entity_id=patient_id,
        patient_id=patient_id,
        after={"grant_minutes": BREAK_GLASS_MINUTES},
        reason=reason,
    )
    db.flush()
    granted_until = ensure_utc(row.at) + timedelta(minutes=BREAK_GLASS_MINUTES)  # type: ignore[operator]
    db.commit()
    return BreakGlassResponse(patient_id=patient_id, granted_until=granted_until)
