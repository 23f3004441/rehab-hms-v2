"""
Administrative Command Line Interface (CLI)
Provides administrative commands for centre initialization and user management.
"""
import argparse
import getpass
from sqlalchemy import select

from .core.database import make_engine, factory, init_db
from .models import User
from .services import lock_writes
from .security import hasher
from .schemas import UserInput

def main():
    parser = argparse.ArgumentParser(description="Rehab HMS Administrative Tool")
    parser.add_argument("command", choices=["init-centre", "create-user", "assign-clinical-lead"])
    parser.add_argument("--username", help="Staff username")
    parser.add_argument("--name", help="Staff full name")
    parser.add_argument(
        "--role", 
        choices=["admin", "reception", "clinical_lead", "therapist", "nurse", "accounts"], 
        default="admin",
        help="Staff access role"
    )
    parser.add_argument("--must-change-password", action="store_true", default=False)
    args = parser.parse_args()

    engine = make_engine()

    if args.command == "init-centre":
        init_db(engine)
        print("Centre initialised successfully.")
        return

    with factory(engine)() as db, db.begin():
        lock_writes(db)
        if args.command == "assign-clinical-lead":
            if not args.username:
                parser.error("--username is required for assign-clinical-lead")
            user = db.scalar(select(User).where(User.username == args.username.lower()))
            if not user:
                raise SystemExit(f"User {args.username} not found.")
            user.role = "clinical_lead"
            print(f"Assigned Clinical Lead role to {user.username} ({user.name}).")
        elif args.command == "create-user":
            if not args.username or not args.name:
                parser.error("--username and --name are required for create-user")
            password = getpass.getpass("Password (12+ characters): ")
            if password != getpass.getpass("Confirm password: "):
                raise SystemExit("Passwords differ.")
            data = UserInput(
                username=args.username, 
                name=args.name, 
                role=args.role, 
                password=password, 
                must_change_password=args.must_change_password
            )
            if db.scalar(select(User.id).where(User.username == data.username)):
                raise SystemExit("Username already exists.")
            db.add(User(
                username=data.username, 
                name=data.name, 
                role=data.role, 
                password_hash=hasher.hash(data.password), 
                must_change_password=data.must_change_password
            ))
            print(f"Created user {data.username} with role {data.role}.")

if __name__ == "__main__":
    main()
