"""Bootstrap roles/permissions from DEFAULT_ROLES and create the single initial admin user."""
from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import sys

from sqlalchemy import select


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import check_alembic_head, factory, make_engine
from app.models import RoleDefinition, User, uid
from app.schemas import UserInput
from app.security import hasher
from app.services import DEFAULT_ROLES


def _resolve_password(prompt_fn=getpass.getpass) -> str:
    env_pw = os.getenv("ADMIN_PASSWORD") or os.getenv("HOSPAI_ADMIN_PASSWORD")
    if env_pw:
        return env_pw
    pw = prompt_fn("Admin password (minimum 6 characters): ")
    confirm = prompt_fn("Confirm admin password: ")
    if pw != confirm:
        raise ValueError("Passwords do not match.")
    return pw


def create_initial_admin(
    *,
    db_url: str | None = None,
    username: str = "admin",
    name: str = "System Administrator",
    password: str | None = None,
) -> dict:
    """Create canonical roles/permissions and the ONE first admin user; refuse if any user exists."""
    engine = make_engine(db_url or settings.DATABASE_URL)
    try:
        check_alembic_head(engine)
        session_factory = factory(engine)
        with session_factory() as db, db.begin():
            existing_user = db.scalar(select(User.id).limit(1))
            if existing_user is not None:
                raise RuntimeError("Refusing to create admin: at least one user already exists in the database.")

            raw_pw = password if password is not None else _resolve_password()
            validated = UserInput(
                username=username.strip().lower(),
                name=name.strip(),
                role="admin",
                password=raw_pw,
                must_change_password=False,
                active=True,
            )

            existing_roles = {r.id: r for r in db.scalars(select(RoleDefinition))}
            roles_created = 0
            for r in DEFAULT_ROLES:
                if r["id"] not in existing_roles:
                    db.add(RoleDefinition(
                        id=r["id"],
                        name=r["name"],
                        description=r["description"],
                        patient_scope=r["patient_scope"],
                        permissions=r["permissions"],
                        is_system=r["is_system"],
                    ))
                    roles_created += 1

            admin_id = "admin" if validated.username == "admin" else uid()
            db.add(User(
                id=admin_id,
                username=validated.username,
                name=validated.name,
                role="admin",
                password_hash=hasher.hash(validated.password),
                active=True,
                must_change_password=False,
            ))

        return {
            "username": validated.username,
            "role": "admin",
            "roles_created": roles_created,
            "total_roles": len(DEFAULT_ROLES),
        }
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create default roles/permissions and the single initial admin user."
    )
    parser.add_argument("--db", default=None, help="Optional SQLite DB path (defaults to DATABASE_URL / hospai.db)")
    parser.add_argument("--username", default="admin", help="Initial admin username (default: admin)")
    parser.add_argument("--name", default="System Administrator", help="Initial admin full name")
    args = parser.parse_args(argv)

    db_url = f"sqlite:///{Path(args.db).resolve().as_posix()}" if args.db else None
    try:
        res = create_initial_admin(
            db_url=db_url,
            username=args.username,
            name=args.name,
        )
    except (RuntimeError, ValueError, SystemExit) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Created {res['roles_created']} role definition(s) (total registry={res['total_roles']}) "
        f"and initial admin user '{res['username']}'."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
