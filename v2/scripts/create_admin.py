"""Create the initial Admin staff record, user account, and role assignment."""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import date
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import func, select
from sqlalchemy.orm import Session

V2_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(V2_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(V2_BACKEND_DIR))

import app.models  # noqa: E402, F401
from app.db.codes import CODE_PREFIXES, next_code  # noqa: E402
from app.db.session import create_db_engine, create_session_factory  # noqa: E402
from app.models.enums import StaffStatus  # noqa: E402
from app.models.foundation import Branch, Role, Staff, StaffBranch, StaffRole, UserAccount  # noqa: E402

_PH = PasswordHasher()


def create_admin_user(
    session: Session,
    *,
    username: str,
    password: str,
    full_name: str,
    email: str | None = None,
    phone: str | None = None,
) -> tuple[Staff, UserAccount]:
    """Create a staff member, user account, branch link, and Admin role assignment."""
    clean_username = username.strip()
    if not clean_username:
        raise ValueError("Username must not be empty")
    if not password:
        raise ValueError("Password must not be empty")

    branch = session.scalar(select(Branch).order_by(Branch.id.asc()).limit(1))
    if branch is None:
        raise RuntimeError("Default branch not found. Run v2/scripts/bootstrap.py first.")

    admin_role = session.scalar(select(Role).where(Role.name == "Admin"))
    if admin_role is None:
        raise RuntimeError("Admin role not found. Run v2/scripts/bootstrap.py first.")

    existing = session.scalar(
        select(UserAccount).where(func.lower(UserAccount.username) == clean_username.lower())
    )
    if existing is not None:
        raise ValueError(f"UserAccount with username {clean_username!r} already exists.")

    staff = Staff(
        code=next_code(session, CODE_PREFIXES["staff"]),
        full_name=full_name.strip(),
        phone=phone.strip() if phone else None,
        email=email.strip() if email else None,
        designation="Administrator",
        joined_on=date.today(),
        status=StaffStatus.ACTIVE.value,
    )
    session.add(staff)
    session.flush()

    session.add(StaffBranch(staff_id=staff.id, branch_id=branch.id, created_by_staff_id=staff.id))

    account = UserAccount(
        staff_id=staff.id,
        username=clean_username,
        password_hash=_PH.hash(password),
        is_active=True,
        must_change_password=False,
        created_by_staff_id=staff.id,
        updated_by_staff_id=staff.id,
    )
    session.add(account)
    session.flush()

    session.add(StaffRole(staff_id=staff.id, role_id=admin_role.id, created_by_staff_id=staff.id))
    session.flush()
    return staff, account


def main() -> int:
    parser = argparse.ArgumentParser(description="Create initial HosPAI v2 admin account.")
    parser.add_argument("--username", required=True, help="Admin login username")
    parser.add_argument("--full-name", required=True, help="Full name of the admin staff member")
    parser.add_argument("--email", default=None, help="Optional email address")
    parser.add_argument("--phone", default=None, help="Optional phone number")
    parser.add_argument("--password", default=None, help="Password (prompts interactively if omitted)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Admin password: ")
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        with session.begin():
            staff, account = create_admin_user(
                session,
                username=args.username,
                password=password,
                full_name=args.full_name,
                email=args.email,
                phone=args.phone,
            )
        print(f"Created admin user {account.username!r} for staff {staff.code} ({staff.full_name}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
